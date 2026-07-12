"""FR-12: the-odds-api poller → odds_snapshots.

Fetches live h2h (1X2) odds for ONE league and writes an intraday snapshot per
(match, bookmaker, outcome). Designed to run on a GitHub Actions cron in the
48h window before kickoff — see .github/workflows/poll-odds.yml.

Quota discipline (CLAUDE.md): the free tier is ~500 requests/month. Each call to
this poller costs exactly one request (one sport, one market, one region set).
We log the remaining quota from the response headers and refuse to run below a
safety floor so a rerun can never silently blow the budget.

Run manually:
    python -m backend.poller.poll_odds
    python -m backend.poller.poll_odds --sport soccer_epl --dry-run
"""

import argparse
import logging
import os
import sys
from datetime import datetime, timezone

import requests
from dotenv import load_dotenv
from sqlalchemy.orm import Session

from backend.database import SessionLocal
from backend.etl.alias_resolver import resolve_team_name
from backend.models.tables import Bookmaker, League, Match, OddsSnapshot

load_dotenv()

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("poll_odds")

API_BASE = "https://api.the-odds-api.com/v4"

# the-odds-api sport_key → football-data league code (+ display metadata).
# Keep this to leagues we actually ingest historically so snapshots line up.
SPORT_TO_LEAGUE = {
    "soccer_epl": {"code": "E0", "name": "Premier League", "country": "England"},
    "soccer_spain_la_liga": {"code": "SP1", "name": "La Liga", "country": "Spain"},
    "soccer_germany_bundesliga": {"code": "D1", "name": "Bundesliga", "country": "Germany"},
}

# Sharp reference books. Everything else is treated as 'soft'.
SHARP_BOOKS = {"pinnacle", "betfair_ex_eu", "betfair_ex_uk", "smarkets", "matchbook"}

# Refuse to poll if fewer than this many requests remain for the month.
QUOTA_FLOOR = int(os.getenv("ODDS_API_QUOTA_FLOOR", "20"))


def _kind_for(book_key: str) -> str:
    return "sharp" if book_key.lower() in SHARP_BOOKS else "soft"


def _get_or_create_league(session: Session, sport_key: str) -> League:
    meta = SPORT_TO_LEAGUE.get(sport_key)
    if not meta:
        raise ValueError(
            f"Unknown sport '{sport_key}'. Known: {', '.join(SPORT_TO_LEAGUE)}"
        )
    league = session.query(League).filter_by(code=meta["code"]).first()
    if not league:
        league = League(code=meta["code"], name=meta["name"], country=meta["country"])
        session.add(league)
        session.flush()
        logger.info("Created league %s (%s)", meta["code"], meta["name"])
    return league


def _get_or_create_bookmaker(session: Session, book_key: str, title: str) -> Bookmaker:
    # We store bookmakers by their human title (matching the historical loader's
    # names like 'Pinnacle', 'Bet365') so both data sources share book rows.
    name = title.strip()
    bk = session.query(Bookmaker).filter(Bookmaker.name.ilike(name)).first()
    if not bk:
        bk = Bookmaker(name=name, kind=_kind_for(book_key))
        session.add(bk)
        session.flush()
        logger.info("Created bookmaker %s (%s)", name, bk.kind)
    return bk


def _season_for(dt: datetime) -> str:
    """Football season code 'YYNN' — Aug–Jul spans two calendar years."""
    y = dt.year
    start = y if dt.month >= 8 else y - 1
    return f"{str(start)[2:]}{str(start + 1)[2:]}"


def _find_or_create_match(
    session: Session,
    league: League,
    home_team_id: int,
    away_team_id: int,
    commence: datetime,
) -> Match:
    """Locate the upcoming fixture, or create it (result NULL) if unseen.

    Live fixtures usually aren't in the historical load yet, so we match on
    (league, home, away) within a ±3 day window of commence_time and otherwise
    create a placeholder match to attach snapshots to.
    """
    from datetime import timedelta

    lo, hi = commence - timedelta(days=3), commence + timedelta(days=3)
    match = (
        session.query(Match)
        .filter(
            Match.league_id == league.id,
            Match.home_team_id == home_team_id,
            Match.away_team_id == away_team_id,
            Match.kickoff_utc.between(lo, hi),
        )
        .first()
    )
    if match:
        return match

    match = Match(
        league_id=league.id,
        season=_season_for(commence),
        kickoff_utc=commence,
        home_team_id=home_team_id,
        away_team_id=away_team_id,
    )
    session.add(match)
    session.flush()
    logger.info("Created upcoming match %s (team %s vs %s)", match.id, home_team_id, away_team_id)
    return match


def _parse_commence(iso: str) -> datetime:
    # the-odds-api returns e.g. "2026-07-12T14:00:00Z"
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(timezone.utc).replace(tzinfo=None)


def _outcome_letter(name: str, home: str, away: str) -> str | None:
    if name == "Draw":
        return "D"
    if name == home:
        return "H"
    if name == away:
        return "A"
    return None


def fetch_odds(sport_key: str, api_key: str, regions: str = "eu,uk") -> tuple[list, dict]:
    """Return (events, quota) from the-odds-api. One HTTP request = one quota unit."""
    url = f"{API_BASE}/sports/{sport_key}/odds"
    params = {
        "apiKey": api_key,
        "regions": regions,
        "markets": "h2h",
        "oddsFormat": "decimal",
        "dateFormat": "iso",
    }
    resp = requests.get(url, params=params, timeout=30)
    quota = {
        "remaining": resp.headers.get("x-requests-remaining"),
        "used": resp.headers.get("x-requests-used"),
    }
    resp.raise_for_status()
    return resp.json(), quota


def run(sport_key: str, dry_run: bool = False) -> int:
    """Poll once and persist snapshots. Returns number of snapshot rows written."""
    api_key = os.getenv("ODDS_API_KEY")
    if not api_key or api_key == "your_key_here":
        logger.error("ODDS_API_KEY not set — skipping poll (historical dashboard unaffected).")
        return 0

    try:
        events, quota = fetch_odds(sport_key, api_key)
    except requests.HTTPError as exc:
        logger.error("the-odds-api request failed: %s", exc)
        return 0

    remaining = quota.get("remaining")
    logger.info("Quota: %s remaining, %s used this cycle", remaining, quota.get("used"))
    if remaining is not None and remaining.lstrip("-").isdigit() and int(remaining) < QUOTA_FLOOR:
        logger.warning(
            "Only %s requests remaining (floor=%s). Aborting to protect the monthly budget.",
            remaining, QUOTA_FLOOR,
        )
        return 0

    if not events:
        logger.info("No events returned for %s (no fixtures in window).", sport_key)
        return 0

    captured = datetime.now(timezone.utc).replace(tzinfo=None)
    session = SessionLocal()
    written = 0
    try:
        league = _get_or_create_league(session, sport_key)
        for ev in events:
            home_name, away_name = ev.get("home_team"), ev.get("away_team")
            if not (home_name and away_name):
                continue
            commence = _parse_commence(ev["commence_time"])

            home = resolve_team_name(session, home_name, league.id,
                                     league_code=league.code, source="the-odds-api")
            away = resolve_team_name(session, away_name, league.id,
                                     league_code=league.code, source="the-odds-api")
            match = _find_or_create_match(session, league, home.id, away.id, commence)

            for book in ev.get("bookmakers", []):
                bk = _get_or_create_bookmaker(session, book["key"], book.get("title", book["key"]))
                h2h = next((m for m in book.get("markets", []) if m["key"] == "h2h"), None)
                if not h2h:
                    continue
                for oc in h2h.get("outcomes", []):
                    letter = _outcome_letter(oc.get("name", ""), home_name, away_name)
                    price = oc.get("price")
                    if letter is None or not price:
                        continue
                    session.add(OddsSnapshot(
                        match_id=match.id,
                        bookmaker_id=bk.id,
                        captured_utc=captured,
                        outcome=letter,
                        decimal_odds=float(price),
                        source="the-odds-api",
                    ))
                    written += 1

        if dry_run:
            logger.info("[dry-run] would write %s snapshots — rolling back.", written)
            session.rollback()
        else:
            session.commit()
            logger.info("Wrote %s snapshots across %s events.", written, len(events))
            # Refresh the steam feed against the newly-arrived snapshots.
            from backend.analytics.steam import detect_steam_moves
            detect_steam_moves(session)
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()

    return written


def main() -> None:
    parser = argparse.ArgumentParser(description="Poll the-odds-api for live 1X2 odds.")
    parser.add_argument(
        "--sport",
        default=os.getenv("ODDS_API_SPORT", "soccer_epl"),
        help="the-odds-api sport_key (default from ODDS_API_SPORT).",
    )
    parser.add_argument("--dry-run", action="store_true", help="Fetch and parse but don't commit.")
    args = parser.parse_args()

    try:
        run(args.sport, dry_run=args.dry_run)
    except ValueError as exc:
        logger.error(str(exc))
        sys.exit(1)


if __name__ == "__main__":
    main()
