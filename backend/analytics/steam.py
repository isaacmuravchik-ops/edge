"""FR-14: steam-move detector.

A "steam move" is a sharp, sudden shortening of a line: the market's implied
probability for an outcome jumps up (odds drop) by more than a threshold between
two consecutive snapshots. When it happens at Pinnacle it's the cleanest signal
of informed money hitting the market.

detect_steam_moves() scans each (match, bookmaker, outcome) snapshot series in
time order and writes flagged moves to the steam_moves table. get_steam_feed()
returns a ranked feed of fixtures with recent sharp activity for /steam-feed.

Default threshold: an implied-prob increase > 0.03 (3 percentage points) within a
single polling window. Only *shortening* (delta_prob > 0) counts as steam —
drifting out is not a sharp signal.
"""

import logging
from collections import defaultdict

from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.models.tables import Bookmaker, League, Match, OddsSnapshot, SteamMove, Team

logger = logging.getLogger(__name__)

DEFAULT_THRESHOLD = 0.03       # implied-prob jump to flag as steam
DEFAULT_MAX_WINDOW_S = 5400    # ignore gaps > 90 min (missed polls aren't "sudden")


def detect_steam_moves(
    session: Session,
    threshold: float = DEFAULT_THRESHOLD,
    max_window_seconds: int = DEFAULT_MAX_WINDOW_S,
    sharp_only: bool = False,
    match_id: int | None = None,
) -> int:
    """Scan snapshots and upsert steam_moves. Returns the count of new moves.

    Idempotent: the (match, bookmaker, outcome, detected_utc) unique constraint
    means re-running over the same snapshots won't duplicate rows.
    """
    q = (
        session.query(OddsSnapshot, Bookmaker.kind)
        .join(Bookmaker, OddsSnapshot.bookmaker_id == Bookmaker.id)
    )
    if sharp_only:
        q = q.filter(Bookmaker.kind == "sharp")
    if match_id is not None:
        q = q.filter(OddsSnapshot.match_id == match_id)
    q = q.order_by(
        OddsSnapshot.match_id,
        OddsSnapshot.bookmaker_id,
        OddsSnapshot.outcome,
        OddsSnapshot.captured_utc,
    )

    # Group into per-series ordered lists.
    series: dict[tuple, list] = defaultdict(list)
    for snap, _kind in q.all():
        series[(snap.match_id, snap.bookmaker_id, snap.outcome)].append(snap)

    new_moves = 0
    for (m_id, bk_id, outcome), snaps in series.items():
        for prev, curr in zip(snaps, snaps[1:]):
            if not prev.decimal_odds or not curr.decimal_odds:
                continue
            gap = (curr.captured_utc - prev.captured_utc).total_seconds()
            if gap <= 0 or gap > max_window_seconds:
                continue

            from_prob = 1.0 / prev.decimal_odds
            to_prob = 1.0 / curr.decimal_odds
            delta = to_prob - from_prob
            if delta < threshold:  # only shortening beyond the threshold is steam
                continue

            exists = (
                session.query(SteamMove.id)
                .filter_by(
                    match_id=m_id,
                    bookmaker_id=bk_id,
                    outcome=outcome,
                    detected_utc=curr.captured_utc,
                )
                .first()
            )
            if exists:
                continue

            session.add(SteamMove(
                match_id=m_id,
                bookmaker_id=bk_id,
                outcome=outcome,
                detected_utc=curr.captured_utc,
                from_utc=prev.captured_utc,
                from_odds=prev.decimal_odds,
                to_odds=curr.decimal_odds,
                from_prob=round(from_prob, 6),
                to_prob=round(to_prob, 6),
                delta_prob=round(delta, 6),
                window_seconds=int(gap),
            ))
            new_moves += 1

    session.commit()
    logger.info("Detected %s new steam move(s) (threshold=%.3f)", new_moves, threshold)
    return new_moves


def get_steam_feed(
    session: Session,
    league_code: str | None = None,
    limit: int = 50,
) -> list[dict]:
    """Ranked feed of fixtures with recent sharp moves.

    One row per fixture, aggregating its steam moves: total count, biggest
    single jump, most recent detection, and whether Pinnacle was involved
    (a sharp move at the reference book is the strongest signal).
    """
    home = Team.__table__.alias("home")
    away = Team.__table__.alias("away")

    q = (
        session.query(
            SteamMove, Match, League, Bookmaker,
            home.c.name.label("home_name"),
            away.c.name.label("away_name"),
        )
        .join(Match, SteamMove.match_id == Match.id)
        .join(League, Match.league_id == League.id)
        .join(Bookmaker, SteamMove.bookmaker_id == Bookmaker.id)
        .join(home, Match.home_team_id == home.c.id)
        .join(away, Match.away_team_id == away.c.id)
    )
    if league_code:
        q = q.filter(League.code == league_code)

    fixtures: dict[int, dict] = {}
    for sm, match, league, bk, home_name, away_name in q.all():
        f = fixtures.get(match.id)
        if f is None:
            f = {
                "match_id": match.id,
                "league_code": league.code,
                "league_name": league.name,
                "home_team": home_name,
                "away_team": away_name,
                "kickoff_utc": match.kickoff_utc.isoformat() if match.kickoff_utc else None,
                "move_count": 0,
                "max_delta_prob": 0.0,
                "last_move_utc": None,
                "pinnacle_move": False,
                "moves": [],
            }
            fixtures[match.id] = f

        f["move_count"] += 1
        f["max_delta_prob"] = max(f["max_delta_prob"], sm.delta_prob)
        det = sm.detected_utc.isoformat() if sm.detected_utc else None
        if det and (f["last_move_utc"] is None or det > f["last_move_utc"]):
            f["last_move_utc"] = det
        if bk.name.lower() == "pinnacle" or bk.kind == "sharp":
            f["pinnacle_move"] = True
        f["moves"].append({
            "bookmaker": bk.name,
            "kind": bk.kind,
            "outcome": sm.outcome,
            "from_odds": sm.from_odds,
            "to_odds": sm.to_odds,
            "delta_prob": round(sm.delta_prob, 4),
            "detected_utc": det,
        })

    feed = list(fixtures.values())
    for f in feed:
        f["moves"].sort(key=lambda m: m["delta_prob"], reverse=True)
        f["max_delta_prob"] = round(f["max_delta_prob"], 4)

    # Rank: sharp involvement first, then biggest jump, then recency.
    feed.sort(
        key=lambda f: (f["pinnacle_move"], f["max_delta_prob"], f["last_move_utc"] or ""),
        reverse=True,
    )
    return feed[:limit]


if __name__ == "__main__":
    # Re-scan all snapshots for steam moves. Safe to re-run (idempotent).
    from backend.database import SessionLocal

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    _s = SessionLocal()
    try:
        detect_steam_moves(_s)
    finally:
        _s.close()
