"""FR-1: football-data.co.uk CSV loader.

Downloads season CSVs and upserts matches + open/close odds into Postgres.
Run directly:  python -m backend.etl.load_historical
"""

import io
import logging
from datetime import datetime

import pandas as pd
import requests
from sqlalchemy.orm import Session

from backend.database import SessionLocal
from backend.etl.alias_resolver import resolve_team_name
from backend.models.tables import Bookmaker, League, Match, OddsOpenClose

logger = logging.getLogger(__name__)

# ── Constants ────────────────────────────────────────────────────────────────

BASE_URL = "https://www.football-data.co.uk/mmz4281/{season}/{division}.csv"

LEAGUE_META: dict[str, tuple[str, str]] = {
    "E0": ("Premier League", "England"),
    "SP1": ("La Liga", "Spain"),
    "D1": ("Bundesliga", "Germany"),
    "I1": ("Serie A", "Italy"),
    "F1": ("Ligue 1", "France"),
}

BOOKMAKER_META: dict[str, tuple[str, str]] = {
    "B365": ("Bet365", "soft"),
    "PS":   ("Pinnacle", "sharp"),
    "WH":   ("William Hill", "soft"),
    "VC":   ("VC Bet", "soft"),
    "BW":   ("BetWin", "soft"),
    "IW":   ("Interwetten", "soft"),
}

# Columns in the CSV: (open_h, open_d, open_a, close_h, close_d, close_a)
BOOKMAKER_COLUMNS: dict[str, tuple[str, str, str, str, str, str]] = {
    "B365": ("B365H",  "B365D",  "B365A",  "B365CH", "B365CD", "B365CA"),
    "PS":   ("PSH",    "PSD",    "PSA",    "PSCH",   "PSCD",   "PSCA"),
    "WH":   ("WHH",    "WHD",    "WHA",    "WHCH",   "WHCD",   "WHCA"),
    "VC":   ("VCH",    "VCD",    "VCA",    "VCCH",   "VCCD",   "VCCA"),
    "BW":   ("BWH",    "BWD",    "BWA",    None,     None,     None),
    "IW":   ("IWH",    "IWD",    "IWA",    None,     None,     None),
}

DEFAULT_DIVISIONS = ["E0", "SP1", "D1"]
DEFAULT_SEASONS   = ["2122", "2223", "2324", "2425"]

# ── Helpers ──────────────────────────────────────────────────────────────────


def _safe_float(val) -> float | None:
    try:
        f = float(val)
        return f if f > 1.0 else None  # odds of ≤1 are invalid
    except (ValueError, TypeError):
        return None


def _parse_date(date_str: str) -> datetime:
    for fmt in ("%d/%m/%Y", "%d/%m/%y"):
        try:
            return datetime.strptime(date_str.strip(), fmt)
        except ValueError:
            continue
    raise ValueError(f"Cannot parse date: {date_str!r}")


def _get_or_create_league(session: Session, code: str) -> League:
    league = session.query(League).filter_by(code=code).first()
    if not league:
        name, country = LEAGUE_META.get(code, (code, "Unknown"))
        league = League(code=code, name=name, country=country)
        session.add(league)
        session.flush()
    return league


def _get_or_create_bookmaker(session: Session, bk_code: str) -> Bookmaker:
    name, kind = BOOKMAKER_META.get(bk_code, (bk_code, "soft"))
    bk = session.query(Bookmaker).filter_by(name=name).first()
    if not bk:
        bk = Bookmaker(name=name, kind=kind)
        session.add(bk)
        session.flush()
    return bk


# ── Core loader ──────────────────────────────────────────────────────────────


def load_csv(division: str, season: str, session: Session) -> tuple[int, int]:
    """Download one CSV and upsert its matches + odds. Returns (loaded, skipped)."""
    url = BASE_URL.format(season=season, division=division)
    logger.info("Fetching %s", url)

    try:
        resp = requests.get(url, timeout=30)
        resp.raise_for_status()
    except requests.RequestException as exc:
        logger.error("Failed to fetch %s: %s", url, exc)
        return 0, 0

    # football-data CSVs sometimes have trailing commas → unnamed empty columns
    df = pd.read_csv(
        io.StringIO(resp.text),
        on_bad_lines="skip",
        encoding="latin-1",  # some old files use latin-1
    )
    df = df.dropna(how="all").dropna(subset=["HomeTeam", "AwayTeam", "Date"])

    league = _get_or_create_league(session, division)
    loaded = skipped = 0

    for _, row in df.iterrows():
        try:
            home_name = str(row["HomeTeam"]).strip()
            away_name = str(row["AwayTeam"]).strip()
            if not home_name or home_name == "nan":
                continue

            kickoff = _parse_date(str(row["Date"]))

            home_team = resolve_team_name(session, home_name, league.id, division, season)
            away_team = resolve_team_name(session, away_name, league.id, division, season)

            ftr = str(row.get("FTR", "")).strip()
            result = ftr if ftr in ("H", "D", "A") else None
            hg = _safe_float(row.get("FTHG"))
            ag = _safe_float(row.get("FTAG"))

            # Upsert match
            match = session.query(Match).filter_by(
                league_id=league.id,
                season=season,
                kickoff_utc=kickoff,
                home_team_id=home_team.id,
                away_team_id=away_team.id,
            ).first()

            if match:
                if result:
                    match.result = result
                    match.home_goals = int(hg) if hg else None
                    match.away_goals = int(ag) if ag else None
            else:
                match = Match(
                    league_id=league.id,
                    season=season,
                    kickoff_utc=kickoff,
                    home_team_id=home_team.id,
                    away_team_id=away_team.id,
                    result=result,
                    home_goals=int(hg) if hg else None,
                    away_goals=int(ag) if ag else None,
                )
                session.add(match)
                session.flush()

            # Odds per bookmaker
            for bk_code, cols in BOOKMAKER_COLUMNS.items():
                oh_col, od_col, oa_col, ch_col, cd_col, ca_col = cols

                open_h = _safe_float(row.get(oh_col)) if oh_col else None
                open_d = _safe_float(row.get(od_col)) if od_col else None
                open_a = _safe_float(row.get(oa_col)) if oa_col else None
                close_h = _safe_float(row.get(ch_col)) if ch_col else None
                close_d = _safe_float(row.get(cd_col)) if cd_col else None
                close_a = _safe_float(row.get(ca_col)) if ca_col else None

                if all(v is None for v in [open_h, open_d, open_a, close_h, close_d, close_a]):
                    continue

                bk = _get_or_create_bookmaker(session, bk_code)

                oc = session.query(OddsOpenClose).filter_by(
                    match_id=match.id,
                    bookmaker_id=bk.id,
                ).first()

                if oc:
                    oc.open_h  = open_h  or oc.open_h
                    oc.open_d  = open_d  or oc.open_d
                    oc.open_a  = open_a  or oc.open_a
                    oc.close_h = close_h or oc.close_h
                    oc.close_d = close_d or oc.close_d
                    oc.close_a = close_a or oc.close_a
                else:
                    session.add(OddsOpenClose(
                        match_id=match.id,
                        bookmaker_id=bk.id,
                        open_h=open_h, open_d=open_d, open_a=open_a,
                        close_h=close_h, close_d=close_d, close_a=close_a,
                    ))

            loaded += 1

        except Exception as exc:
            logger.warning("Skipping row in %s %s: %s", division, season, exc)
            skipped += 1

    session.commit()
    logger.info("  → loaded %d, skipped %d (%s %s)", loaded, skipped, division, season)
    return loaded, skipped


def run_historical_load(
    divisions: list[str] | None = None,
    seasons: list[str] | None = None,
) -> None:
    divisions = divisions or DEFAULT_DIVISIONS
    seasons   = seasons   or DEFAULT_SEASONS

    with SessionLocal() as session:
        for division in divisions:
            for season in seasons:
                load_csv(division, season, session)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    run_historical_load()
