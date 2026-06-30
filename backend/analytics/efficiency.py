"""FR-5, FR-6, FR-7, FR-8: Phase 2 analytics — efficiency dashboard.

All four functions run in Python over ORM rows; for production scale, replace
with Postgres materialized views and refresh after each ETL run.
"""

import math
import logging
from collections import defaultdict

from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.models.tables import Bookmaker, FairProb, League, Match, OddsOpenClose

logger = logging.getLogger(__name__)


# ── Shared query helper ───────────────────────────────────────────────────────

def _iter_fair_probs(session, method, league_code=None, bookmaker_name=None):
    """Yield (fp, match, league, bookmaker) for completed matches."""
    q = (
        session.query(FairProb, Match, League, Bookmaker)
        .join(Match, FairProb.match_id == Match.id)
        .join(League, Match.league_id == League.id)
        .join(Bookmaker, FairProb.bookmaker_id == Bookmaker.id)
        .filter(FairProb.method == method)
        .filter(Match.result.isnot(None))
    )
    if league_code:
        q = q.filter(League.code == league_code)
    if bookmaker_name:
        q = q.filter(Bookmaker.name == bookmaker_name)
    yield from q.all()


# ── FR-5: Calibration ─────────────────────────────────────────────────────────

def get_calibration(
    session: Session,
    league_code: str | None = None,
    method: str = "multiplicative",
    bookmaker_name: str | None = None,
) -> dict:
    """
    Reliability diagram data: bin de-vigged fair probs into 5% buckets and
    compare to actual outcome rates. Also returns Brier score and log loss.

    Each (match, bookmaker) row contributes 3 points: one per outcome (H/D/A).
    """
    N_BINS = 20  # 5% each
    bins: dict[int, dict] = defaultdict(lambda: {"sum_p": 0.0, "n_actual": 0, "count": 0})
    points: list[tuple[float, int]] = []

    for fp, match, league, bk in _iter_fair_probs(session, method, league_code, bookmaker_name):
        for p, outcome in [(fp.p_home, "H"), (fp.p_draw, "D"), (fp.p_away, "A")]:
            if p is None:
                continue
            actual = 1 if match.result == outcome else 0
            bucket = min(int(p * N_BINS), N_BINS - 1)
            bins[bucket]["sum_p"] += p
            bins[bucket]["n_actual"] += actual
            bins[bucket]["count"] += 1
            points.append((p, actual))

    if not points:
        return {
            "bins": [], "brier_score": None, "log_loss": None,
            "n": 0, "method": method, "league": league_code,
        }

    eps = 1e-7
    brier = sum((p - a) ** 2 for p, a in points) / len(points)
    log_loss = -sum(
        a * math.log(max(p, eps)) + (1 - a) * math.log(max(1 - p, eps))
        for p, a in points
    ) / len(points)

    result_bins = [
        {
            "bucket_center": (i + 0.5) / N_BINS,
            "mean_implied_prob": bins[i]["sum_p"] / bins[i]["count"],
            "actual_frequency": bins[i]["n_actual"] / bins[i]["count"],
            "count": bins[i]["count"],
        }
        for i in range(N_BINS) if i in bins
    ]

    return {
        "bins": sorted(result_bins, key=lambda x: x["bucket_center"]),
        "brier_score": round(brier, 4),
        "log_loss": round(log_loss, 4),
        "n": len(points),
        "method": method,
        "league": league_code,
    }


# ── FR-6: Favourite–longshot bias ─────────────────────────────────────────────

def get_bias(
    session: Session,
    league_code: str | None = None,
    method: str = "multiplicative",
) -> dict:
    """
    Efficiency ratio per implied-probability bucket.

    efficiency_ratio = actual_win_rate / mean_fair_prob
      > 1 → outcome happens more than fair prob implies (favorites underpriced)
      < 1 → outcome happens less than fair prob implies (longshots overpriced)

    Expected shape: upward sloping — longshots have ratio < 1 (LB bias).
    """
    N_BINS = 10  # 10% each for a clean curve
    bins: dict[int, dict] = defaultdict(lambda: {"sum_p": 0.0, "n_actual": 0, "count": 0})

    for fp, match, league, bk in _iter_fair_probs(session, method, league_code):
        for p, outcome in [(fp.p_home, "H"), (fp.p_draw, "D"), (fp.p_away, "A")]:
            if p is None:
                continue
            actual = 1 if match.result == outcome else 0
            bucket = min(int(p * N_BINS), N_BINS - 1)
            bins[bucket]["sum_p"] += p
            bins[bucket]["n_actual"] += actual
            bins[bucket]["count"] += 1

    if not bins:
        return {"bins": [], "method": method, "league": league_code}

    result_bins = []
    for i in range(N_BINS):
        if i not in bins:
            continue
        b = bins[i]
        mean_p = b["sum_p"] / b["count"]
        actual_rate = b["n_actual"] / b["count"]
        result_bins.append({
            "bucket_center": round((i + 0.5) / N_BINS, 3),
            "mean_fair_prob": round(mean_p, 4),
            "actual_frequency": round(actual_rate, 4),
            "efficiency_ratio": round(actual_rate / mean_p, 4) if mean_p > 1e-6 else None,
            "count": b["count"],
        })

    return {
        "bins": sorted(result_bins, key=lambda x: x["bucket_center"]),
        "method": method,
        "league": league_code,
    }


# ── FR-7: Margin tracker ──────────────────────────────────────────────────────

def get_margins(
    session: Session,
    league_code: str | None = None,
    season: str | None = None,
) -> list[dict]:
    """
    Average margin per (bookmaker, league, season), ranked descending by margin.

    Uses fair_probs rows with method='multiplicative' to avoid double-counting
    (both methods store the same margin value since it's computed from raw odds).
    """
    q = (
        session.query(
            Bookmaker.name.label("bookmaker"),
            League.code.label("league_code"),
            League.name.label("league_name"),
            Match.season,
            func.avg(FairProb.margin).label("avg_margin"),
            func.count(FairProb.id).label("n"),
        )
        .join(Match, FairProb.match_id == Match.id)
        .join(League, Match.league_id == League.id)
        .join(Bookmaker, FairProb.bookmaker_id == Bookmaker.id)
        .filter(FairProb.method == "multiplicative")
        .group_by(Bookmaker.name, League.code, League.name, Match.season)
        .order_by(League.code, Match.season, func.avg(FairProb.margin).desc())
    )
    if league_code:
        q = q.filter(League.code == league_code)
    if season:
        q = q.filter(Match.season == season)

    return [
        {
            "bookmaker": r.bookmaker,
            "league_code": r.league_code,
            "league_name": r.league_name,
            "season": r.season,
            "avg_margin": round(float(r.avg_margin), 4) if r.avg_margin is not None else None,
            "n_matches": int(r.n),
        }
        for r in q.all()
    ]


# ── FR-8: Opening vs. closing drift ──────────────────────────────────────────

def get_drift_summary(
    session: Session,
    league_code: str | None = None,
    season: str | None = None,
) -> list[dict]:
    """
    Average open-to-close drift per (bookmaker, league, season).

    Drift = L1 / 2 (total variation distance) between the normalized open and
    close distributions. Range [0, 1]: 0 = no movement, 1 = full reversal.
    Pinnacle typically shows the highest drift (sharp-money attractor).
    """
    q = (
        session.query(OddsOpenClose, Match, League, Bookmaker)
        .join(Match, OddsOpenClose.match_id == Match.id)
        .join(League, Match.league_id == League.id)
        .join(Bookmaker, OddsOpenClose.bookmaker_id == Bookmaker.id)
    )
    if league_code:
        q = q.filter(League.code == league_code)
    if season:
        q = q.filter(Match.season == season)

    agg: dict[tuple, dict] = defaultdict(
        lambda: {"drifts": [], "bookmaker": "", "league_code": "", "league_name": "", "season": "", "kind": ""}
    )

    for oc, match, league, bk in q.all():
        if not (oc.open_h and oc.open_d and oc.open_a and oc.close_h and oc.close_d and oc.close_a):
            continue

        try:
            open_sum = 1 / oc.open_h + 1 / oc.open_d + 1 / oc.open_a
            close_sum = 1 / oc.close_h + 1 / oc.close_d + 1 / oc.close_a
            open_p = (1 / oc.open_h / open_sum, 1 / oc.open_d / open_sum, 1 / oc.open_a / open_sum)
            close_p = (1 / oc.close_h / close_sum, 1 / oc.close_d / close_sum, 1 / oc.close_a / close_sum)
        except ZeroDivisionError:
            continue

        drift = sum(abs(c - o) for c, o in zip(close_p, open_p)) / 2

        key = (bk.name, league.code, match.season)
        g = agg[key]
        g["drifts"].append(drift)
        g["bookmaker"] = bk.name
        g["league_code"] = league.code
        g["league_name"] = league.name
        g["season"] = match.season
        g["kind"] = bk.kind

    result = []
    for g in agg.values():
        if not g["drifts"]:
            continue
        result.append({
            "bookmaker": g["bookmaker"],
            "league_code": g["league_code"],
            "league_name": g["league_name"],
            "season": g["season"],
            "kind": g["kind"],
            "avg_drift": round(sum(g["drifts"]) / len(g["drifts"]), 4),
            "n_matches": len(g["drifts"]),
        })

    result.sort(key=lambda x: (x["league_code"], x["season"], -x["avg_drift"]))
    return result
