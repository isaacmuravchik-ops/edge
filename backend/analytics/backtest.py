"""FR-9: CLV + backtest engine.

Simulate a betting rule against historical open/close odds and measure whether
it beats the closing line. This is the analytical centrepiece of the project.

Core idea
---------
A rule bets at a *soft* book's **opening** price whenever that price carries an
edge versus the **sharp** reference book's (Pinnacle) de-vigged fair probability:

    EV = p_fair_reference * price_taken - 1        # expected value per unit staked
    place the bet when EV > ev_threshold

Every quantity used to *decide* the bet is known at open (no look-ahead): the
soft opening price and Pinnacle's *opening* de-vigged fair prob. The closing
price is only used afterwards, to score closing-line value.

Closing-line value (CLV)
------------------------
    clv_pct  = price_taken / closing_price - 1          # odds space, + = beat close
    clv_prob = p_close_fair - p_taken_fair              # fair-prob space, + = beat close

Both are reported. `clv_pct` is the practitioner-standard scale-free metric;
`clv_prob` is the fair-probability-space version the spec references. Positive
means you secured a better price than the market's close — the gold-standard
proxy for genuine edge.

Bankroll simulation
-------------------
Bets are ordered by kickoff and settled against the actual result. Flat-stake by
default; optional fractional-Kelly sizing. We report ROI/yield, hit rate, CLV
summary, max drawdown and the full equity curve.
"""

import logging
from collections import defaultdict
from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from backend.analytics.devig import multiplicative_devig, shin_devig
from backend.models.tables import Bookmaker, League, Match, OddsOpenClose

logger = logging.getLogger(__name__)

DEVIG_FNS = {"multiplicative": multiplicative_devig, "shin": shin_devig}
SIDES = ("H", "D", "A")


@dataclass
class BacktestRule:
    """A strategy definition. All fields have research-friendly defaults."""

    book: str = "Bet365"              # soft book we take the price at
    side: str = "any"                # 'H' | 'D' | 'A' | 'any'
    ev_threshold: float = 0.02       # min EV vs. reference fair to place a bet
    reference_book: str = "Pinnacle"  # sharp book supplying the fair prob
    devig_method: str = "multiplicative"  # 'multiplicative' | 'shin'
    league: str | None = None
    season: str | None = None
    sizing: str = "flat"             # 'flat' | 'kelly'
    stake: float = 1.0               # flat stake size (units)
    kelly_fraction: float = 0.25     # fractional-Kelly multiplier
    max_kelly_stake: float = 0.05    # cap Kelly stake at this fraction of bankroll
    starting_bankroll: float = 100.0

    def normalized(self) -> dict:
        return {
            "book": self.book,
            "side": self.side,
            "ev_threshold": self.ev_threshold,
            "reference_book": self.reference_book,
            "devig_method": self.devig_method,
            "league": self.league,
            "season": self.season,
            "sizing": self.sizing,
            "stake": self.stake,
            "kelly_fraction": self.kelly_fraction,
            "starting_bankroll": self.starting_bankroll,
        }


@dataclass
class Bet:
    match_id: int
    date: str
    league_code: str
    home: str
    away: str
    side: str
    price_taken: float
    closing_price: float
    p_fair: float          # reference fair prob for the side (at open)
    ev: float
    clv_pct: float
    clv_prob: float
    stake: float
    won: bool
    profit: float = 0.0
    bankroll_after: float = 0.0


@dataclass
class BacktestResult:
    rule: dict
    summary: dict
    bets: list = field(default_factory=list)
    equity_curve: list = field(default_factory=list)
    clv_histogram: list = field(default_factory=list)


def _sided(triple: tuple[float, float, float], side: str) -> float:
    return triple[SIDES.index(side)]


def _fair_probs(oc: OddsOpenClose, which: str, devig_fn) -> tuple[float, float, float] | None:
    """De-vig one book's open or close 1X2 triple. Returns (p_h, p_d, p_a) or None."""
    if which == "open":
        h, d, a = oc.open_h, oc.open_d, oc.open_a
    else:
        h, d, a = oc.close_h, oc.close_d, oc.close_a
    if not (h and d and a):
        return None
    p_h, p_d, p_a, _ = devig_fn(h, d, a)
    return (p_h, p_d, p_a)


def run_backtest(session: Session, rule: BacktestRule) -> BacktestResult:
    """Execute a rule across all matching historical fixtures."""
    devig_fn = DEVIG_FNS.get(rule.devig_method, multiplicative_devig)
    sides = SIDES if rule.side == "any" else (rule.side,)

    # Resolve book ids once.
    soft = session.query(Bookmaker).filter(Bookmaker.name == rule.book).first()
    ref = session.query(Bookmaker).filter(Bookmaker.name == rule.reference_book).first()
    if not soft or not ref:
        missing = rule.book if not soft else rule.reference_book
        raise ValueError(f"Unknown bookmaker: {missing!r}")

    # Pull the candidate matches (completed only) with their soft + reference odds.
    q = (
        session.query(Match, League)
        .join(League, Match.league_id == League.id)
        .filter(Match.result.isnot(None))
    )
    if rule.league:
        q = q.filter(League.code == rule.league)
    if rule.season:
        q = q.filter(Match.season == rule.season)
    matches = q.all()
    match_ids = [m.id for m, _ in matches]

    # Batch-load the two books' odds keyed by match_id.
    odds_by_match: dict[int, dict[int, OddsOpenClose]] = defaultdict(dict)
    if match_ids:
        rows = (
            session.query(OddsOpenClose)
            .filter(
                OddsOpenClose.match_id.in_(match_ids),
                OddsOpenClose.bookmaker_id.in_([soft.id, ref.id]),
            )
            .all()
        )
        for oc in rows:
            odds_by_match[oc.match_id][oc.bookmaker_id] = oc

    bets: list[Bet] = []

    for match, league in matches:
        books = odds_by_match.get(match.id, {})
        soft_oc = books.get(soft.id)
        ref_oc = books.get(ref.id)
        if not soft_oc or not ref_oc:
            continue

        soft_open = _fair_probs_raw(soft_oc, "open")   # raw odds triple, not de-vigged
        soft_close_odds = _fair_probs_raw(soft_oc, "close") or soft_open
        ref_open_fair = _fair_probs(ref_oc, "open", devig_fn)
        if not soft_open or not ref_open_fair:
            continue

        # Fair probs (for CLV in prob-space) from the soft book's own open/close.
        soft_open_fair = _fair_probs(soft_oc, "open", devig_fn)
        soft_close_fair = _fair_probs(soft_oc, "close", devig_fn) or soft_open_fair

        for side in sides:
            price_taken = _sided(soft_open, side)
            closing_price = _sided(soft_close_odds, side)
            if not price_taken or not closing_price:
                continue

            p_fair = _sided(ref_open_fair, side)
            ev = p_fair * price_taken - 1.0
            if ev <= rule.ev_threshold:
                continue

            clv_pct = price_taken / closing_price - 1.0
            clv_prob = (
                _sided(soft_close_fair, side) - _sided(soft_open_fair, side)
                if soft_open_fair and soft_close_fair else 0.0
            )

            bets.append(Bet(
                match_id=match.id,
                date=match.kickoff_utc.strftime("%Y-%m-%d") if match.kickoff_utc else "",
                league_code=league.code,
                home=match.home_team.name if match.home_team else "",
                away=match.away_team.name if match.away_team else "",
                side=side,
                price_taken=round(price_taken, 3),
                closing_price=round(closing_price, 3),
                p_fair=round(p_fair, 4),
                ev=round(ev, 4),
                clv_pct=round(clv_pct, 4),
                clv_prob=round(clv_prob, 4),
                stake=0.0,          # filled during the bankroll sim
                won=(match.result == side),
            ))

    # Chronological bankroll simulation.
    bets.sort(key=lambda b: b.date)
    summary, equity = _simulate_bankroll(bets, rule)
    histogram = _clv_histogram(bets)

    return BacktestResult(
        rule=rule.normalized(),
        summary=summary,
        bets=[b.__dict__ for b in bets],
        equity_curve=equity,
        clv_histogram=histogram,
    )


def _fair_probs_raw(oc: OddsOpenClose, which: str) -> tuple[float, float, float] | None:
    """Raw decimal-odds triple (not de-vigged) for open or close, or None."""
    if which == "open":
        h, d, a = oc.open_h, oc.open_d, oc.open_a
    else:
        h, d, a = oc.close_h, oc.close_d, oc.close_a
    if not (h and d and a):
        return None
    return (h, d, a)


def _kelly_stake(p: float, price: float, bankroll: float, rule: BacktestRule) -> float:
    """Fractional-Kelly stake, capped. b = net odds; f* = (b·p − q) / b."""
    b = price - 1.0
    if b <= 0:
        return 0.0
    q = 1.0 - p
    f_star = (b * p - q) / b
    if f_star <= 0:
        return 0.0
    frac = min(f_star * rule.kelly_fraction, rule.max_kelly_stake)
    return frac * bankroll


def _simulate_bankroll(bets: list[Bet], rule: BacktestRule) -> tuple[dict, list]:
    bankroll = rule.starting_bankroll
    peak = bankroll
    max_dd = 0.0
    total_staked = 0.0
    profit = 0.0
    wins = 0
    equity = [{"n": 0, "date": None, "bankroll": round(bankroll, 4)}]

    for i, bet in enumerate(bets, start=1):
        if rule.sizing == "kelly":
            stake = _kelly_stake(bet.p_fair, bet.price_taken, bankroll, rule)
        else:
            stake = rule.stake
        stake = max(stake, 0.0)

        pnl = stake * (bet.price_taken - 1.0) if bet.won else -stake
        bankroll += pnl
        profit += pnl
        total_staked += stake
        wins += 1 if bet.won else 0

        bet.stake = round(stake, 4)
        bet.profit = round(pnl, 4)
        bet.bankroll_after = round(bankroll, 4)

        peak = max(peak, bankroll)
        if peak > 0:
            max_dd = max(max_dd, (peak - bankroll) / peak)

        equity.append({"n": i, "date": bet.date, "bankroll": round(bankroll, 4)})

    n = len(bets)
    clv_pcts = [b.clv_pct for b in bets]
    beat_close = sum(1 for c in clv_pcts if c > 0)

    summary = {
        "total_bets": n,
        "wins": wins,
        "hit_rate": round(wins / n, 4) if n else None,
        "total_staked": round(total_staked, 4),
        "profit": round(profit, 4),
        "roi": round(profit / total_staked, 4) if total_staked > 0 else None,
        "starting_bankroll": rule.starting_bankroll,
        "final_bankroll": round(bankroll, 4),
        "max_drawdown": round(max_dd, 4),
        "clv_mean_pct": round(sum(clv_pcts) / n, 4) if n else None,
        "clv_median_pct": round(sorted(clv_pcts)[n // 2], 4) if n else None,
        "pct_beat_close": round(beat_close / n, 4) if n else None,
    }
    return summary, equity


def _clv_histogram(bets: list[Bet], n_bins: int = 25) -> list[dict]:
    """Histogram of clv_pct, symmetric around 0, for the FR-10 distribution chart."""
    if not bets:
        return []
    vals = [b.clv_pct for b in bets]
    lo, hi = min(vals), max(vals)
    span = max(abs(lo), abs(hi), 0.01)
    lo, hi = -span, span
    width = (hi - lo) / n_bins
    counts = [0] * n_bins
    for v in vals:
        idx = min(int((v - lo) / width), n_bins - 1)
        idx = max(idx, 0)
        counts[idx] += 1
    return [
        {"bin_center": round(lo + (i + 0.5) * width, 4), "count": counts[i]}
        for i in range(n_bins)
    ]
