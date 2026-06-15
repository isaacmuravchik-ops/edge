"""Populate the fair_probs table from odds_open_close.

Uses closing odds where available, falls back to opening odds.
Run after load_historical to compute both de-vig methods for every row.

    python -m backend.analytics.populate_fair_probs
"""

import logging

from sqlalchemy.orm import Session

from backend.analytics.devig import multiplicative_devig, shin_devig
from backend.database import SessionLocal
from backend.models.tables import FairProb, OddsOpenClose

logger = logging.getLogger(__name__)

METHODS = {
    "multiplicative": multiplicative_devig,
    "shin": shin_devig,
}


def populate_fair_probs(session: Session, match_ids: list[int] | None = None) -> int:
    """Compute and upsert fair_probs rows. Returns number of rows written."""
    query = session.query(OddsOpenClose)
    if match_ids:
        query = query.filter(OddsOpenClose.match_id.in_(match_ids))

    records = query.all()
    written = 0

    for oc in records:
        # Prefer closing odds; fall back to opening
        h = oc.close_h or oc.open_h
        d = oc.close_d or oc.open_d
        a = oc.close_a or oc.open_a

        if not (h and d and a):
            continue  # not enough data for this book/match

        for method, fn in METHODS.items():
            p_h, p_d, p_a, margin = fn(h, d, a)

            existing = session.query(FairProb).filter_by(
                match_id=oc.match_id,
                bookmaker_id=oc.bookmaker_id,
                method=method,
            ).first()

            if existing:
                existing.p_home  = p_h
                existing.p_draw  = p_d
                existing.p_away  = p_a
                existing.margin  = margin
            else:
                session.add(FairProb(
                    match_id=oc.match_id,
                    bookmaker_id=oc.bookmaker_id,
                    method=method,
                    p_home=p_h,
                    p_draw=p_d,
                    p_away=p_a,
                    margin=margin,
                ))

            written += 1

    session.commit()
    logger.info("Wrote %d fair_probs rows", written)
    return written


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    with SessionLocal() as session:
        populate_fair_probs(session)
