from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session

from backend.analytics.devig import compute_fair_probs
from backend.database import get_db
from backend.models.tables import Bookmaker, Match, OddsOpenClose

app = FastAPI(title="EDGE API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/api/devig-compare")
def devig_compare(
    match_id: int,
    bookmaker_id: int | None = None,
    db: Session = Depends(get_db),
):
    """Return multiplicative and Shin de-vigged probabilities for a match.

    Uses closing odds where available, falls back to opening odds.
    Pass bookmaker_id to limit to one book; omit to get all books.
    """
    match = db.query(Match).filter_by(id=match_id).first()
    if not match:
        raise HTTPException(status_code=404, detail="Match not found")

    query = (
        db.query(OddsOpenClose, Bookmaker)
        .join(Bookmaker, OddsOpenClose.bookmaker_id == Bookmaker.id)
        .filter(OddsOpenClose.match_id == match_id)
    )
    if bookmaker_id is not None:
        query = query.filter(OddsOpenClose.bookmaker_id == bookmaker_id)

    results = []
    for oc, bk in query.all():
        h = oc.close_h or oc.open_h
        d = oc.close_d or oc.open_d
        a = oc.close_a or oc.open_a
        if not (h and d and a):
            continue

        results.append({
            "bookmaker": bk.name,
            "kind": bk.kind,
            "odds": {"home": h, "draw": d, "away": a},
            **compute_fair_probs(h, d, a),
        })

    return {"match_id": match_id, "books": results}
