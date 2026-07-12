"""Phase 4 live-layer read models: Drift Tape series + snapshot match list.

These power the animated Drift Tape (FR-13). They read odds_snapshots (written by
the poller) and shape them into per-(bookmaker, outcome) time series plus the
steam markers detected on those same snapshots.
"""

from sqlalchemy.orm import Session

from backend.models.tables import (
    Bookmaker, League, Match, OddsSnapshot, SteamMove, Team,
)

_OUTCOME_LABEL = {"H": "Home", "D": "Draw", "A": "Away"}


def get_snapshot_matches(session: Session, league_code: str | None = None) -> list[dict]:
    """Matches that have at least one live snapshot, newest kickoff first.

    Powers navigation to the Drift Tape — only fixtures with intraday data.
    """
    home = Team.__table__.alias("home")
    away = Team.__table__.alias("away")

    q = (
        session.query(
            Match.id,
            Match.kickoff_utc,
            League.code.label("league_code"),
            League.name.label("league_name"),
            home.c.name.label("home_name"),
            away.c.name.label("away_name"),
        )
        .join(League, Match.league_id == League.id)
        .join(home, Match.home_team_id == home.c.id)
        .join(away, Match.away_team_id == away.c.id)
        .join(OddsSnapshot, OddsSnapshot.match_id == Match.id)
    )
    if league_code:
        q = q.filter(League.code == league_code)

    q = q.group_by(
        Match.id, Match.kickoff_utc, League.code, League.name,
        home.c.name, away.c.name,
    ).order_by(Match.kickoff_utc.desc())

    return [
        {
            "match_id": r.id,
            "league_code": r.league_code,
            "league_name": r.league_name,
            "home_team": r.home_name,
            "away_team": r.away_name,
            "kickoff_utc": r.kickoff_utc.isoformat() if r.kickoff_utc else None,
        }
        for r in q.all()
    ]


def get_match_drift(session: Session, match_id: int) -> dict | None:
    """Drift Tape payload for one match.

    Returns per-(bookmaker, outcome) time series of decimal odds and implied
    probability, plus the steam markers for that fixture. Series are keyed so the
    frontend can colour by outcome (H/D/A) and distinguish sharp vs soft books.
    """
    match = session.query(Match).filter_by(id=match_id).first()
    if not match:
        return None

    home_team = session.query(Team).filter_by(id=match.home_team_id).first()
    away_team = session.query(Team).filter_by(id=match.away_team_id).first()
    league = session.query(League).filter_by(id=match.league_id).first()

    rows = (
        session.query(OddsSnapshot, Bookmaker)
        .join(Bookmaker, OddsSnapshot.bookmaker_id == Bookmaker.id)
        .filter(OddsSnapshot.match_id == match_id)
        .order_by(OddsSnapshot.bookmaker_id, OddsSnapshot.outcome, OddsSnapshot.captured_utc)
        .all()
    )

    series: dict[tuple, dict] = {}
    for snap, bk in rows:
        key = (bk.id, snap.outcome)
        s = series.get(key)
        if s is None:
            s = {
                "bookmaker": bk.name,
                "bookmaker_id": bk.id,
                "kind": bk.kind,
                "outcome": snap.outcome,
                "outcome_label": _OUTCOME_LABEL.get(snap.outcome, snap.outcome),
                "points": [],
            }
            series[key] = s
        s["points"].append({
            "t": snap.captured_utc.isoformat(),
            "decimal_odds": round(snap.decimal_odds, 3),
            "implied_prob": round(1.0 / snap.decimal_odds, 5) if snap.decimal_odds else None,
        })

    steam = (
        session.query(SteamMove, Bookmaker)
        .join(Bookmaker, SteamMove.bookmaker_id == Bookmaker.id)
        .filter(SteamMove.match_id == match_id)
        .order_by(SteamMove.detected_utc)
        .all()
    )
    markers = [
        {
            "bookmaker": bk.name,
            "bookmaker_id": bk.id,
            "kind": bk.kind,
            "outcome": sm.outcome,
            "t": sm.detected_utc.isoformat(),
            "from_odds": sm.from_odds,
            "to_odds": sm.to_odds,
            "delta_prob": round(sm.delta_prob, 4),
        }
        for sm, bk in steam
    ]

    all_points = [p for s in series.values() for p in s["points"]]
    return {
        "match_id": match_id,
        "league_code": league.code if league else None,
        "league_name": league.name if league else None,
        "home_team": home_team.name if home_team else None,
        "away_team": away_team.name if away_team else None,
        "kickoff_utc": match.kickoff_utc.isoformat() if match.kickoff_utc else None,
        "series": sorted(series.values(), key=lambda s: (s["bookmaker"], s["outcome"])),
        "steam_markers": markers,
        "snapshot_count": len(all_points),
        "first_capture": min((p["t"] for p in all_points), default=None),
        "last_capture": max((p["t"] for p in all_points), default=None),
    }
