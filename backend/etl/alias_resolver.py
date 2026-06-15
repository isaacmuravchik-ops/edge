"""Team name resolution across data sources.

football-data.co.uk and the-odds-api use different team name strings.
This module resolves a raw name to the canonical Team row, creating new
entries when a previously-unseen name arrives from football-data (our
primary historical source).  Cross-source mismatches (Phase 4) are
handled by adding aliases to existing rows via the admin interface.
"""

import logging
from datetime import datetime, timezone

from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.models.tables import NameMatchingError, Team

logger = logging.getLogger(__name__)


def resolve_team_name(
    session: Session,
    raw_name: str,
    league_id: int,
    league_code: str = "",
    season: str = "",
    source: str = "football-data",
) -> Team:
    """Return the Team row for raw_name, creating one if it's new.

    Resolution order:
    1. Exact match on Team.name (case-insensitive)
    2. Match anywhere in Team.aliases array (case-insensitive)
    3. Create a new Team row and log the new name for review
    """
    normalized = raw_name.strip()

    # 1. Canonical name match
    team = (
        session.query(Team)
        .filter(
            Team.league_id == league_id,
            func.lower(Team.name) == normalized.lower(),
        )
        .first()
    )
    if team:
        return team

    # 2. Alias match (iterate — ARRAY contains is case-sensitive in PG)
    candidates = session.query(Team).filter(Team.league_id == league_id).all()
    for t in candidates:
        if t.aliases and any(a.lower() == normalized.lower() for a in t.aliases):
            return t

    # 3. New name — create entry and log for manual alias review
    logger.info("New team name '%s' in %s %s — creating entry", normalized, league_code, season)
    team = Team(league_id=league_id, name=normalized, aliases=[])
    session.add(team)
    session.flush()

    _log_new_name(session, normalized, source, league_code, season)
    return team


def _log_new_name(
    session: Session,
    raw_name: str,
    source: str,
    league_code: str,
    season: str,
) -> None:
    err = NameMatchingError(
        raw_name=raw_name,
        source=source,
        league_code=league_code,
        season=season,
        created_at=datetime.now(timezone.utc),
    )
    session.add(err)
