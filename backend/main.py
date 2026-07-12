from typing import Optional

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy import distinct
from sqlalchemy.orm import Session

from backend.analytics.backtest import BacktestRule, run_backtest
from backend.analytics.devig import compute_fair_probs
from backend.analytics.efficiency import get_bias, get_calibration, get_drift_summary, get_margins
from backend.analytics.live import get_match_drift, get_snapshot_matches
from backend.analytics.steam import get_steam_feed
from backend.database import get_db
from backend.models.tables import Bookmaker, League, Match, OddsOpenClose

app = FastAPI(title="EDGE API", version="0.2.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Health ────────────────────────────────────────────────────────────────────

@app.get("/health")
def health():
    return {"status": "ok"}


# ── Reference / filter helpers ────────────────────────────────────────────────

@app.get("/api/leagues")
def leagues(db: Session = Depends(get_db)):
    rows = db.query(League).order_by(League.name).all()
    return [{"code": l.code, "name": l.name, "country": l.country} for l in rows]


@app.get("/api/seasons")
def seasons(db: Session = Depends(get_db)):
    rows = db.query(distinct(Match.season)).order_by(Match.season).all()
    return [r[0] for r in rows]


@app.get("/api/bookmakers")
def bookmakers(db: Session = Depends(get_db)):
    rows = db.query(Bookmaker).order_by(Bookmaker.name).all()
    return [{"id": b.id, "name": b.name, "kind": b.kind} for b in rows]


# ── Phase 1 ───────────────────────────────────────────────────────────────────

@app.get("/api/devig-compare")
def devig_compare(
    match_id: int,
    bookmaker_id: Optional[int] = None,
    db: Session = Depends(get_db),
):
    """Return multiplicative and Shin de-vigged probabilities for a match."""
    from backend.models.tables import Match as MatchModel
    match = db.query(MatchModel).filter_by(id=match_id).first()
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


# ── Phase 2: FR-5 Calibration ─────────────────────────────────────────────────

@app.get("/api/calibration")
def calibration(
    league: Optional[str] = None,
    method: str = "multiplicative",
    bookmaker: Optional[str] = None,
    db: Session = Depends(get_db),
):
    """
    Reliability diagram data: de-vigged fair probs vs. actual outcome rates,
    binned in 5% buckets. Includes Brier score and log loss.

    GET /api/calibration?league=E0&method=multiplicative
    GET /api/calibration?method=shin&bookmaker=Pinnacle
    """
    if method not in ("multiplicative", "shin"):
        raise HTTPException(status_code=400, detail="method must be 'multiplicative' or 'shin'")
    return get_calibration(db, league_code=league, method=method, bookmaker_name=bookmaker)


# ── Phase 2: FR-6 Favourite–longshot bias ─────────────────────────────────────

@app.get("/api/bias")
def bias(
    league: Optional[str] = None,
    method: str = "multiplicative",
    db: Session = Depends(get_db),
):
    """
    Favourite–longshot bias curve: efficiency ratio per 10% implied-prob bucket.

    efficiency_ratio = actual_frequency / mean_fair_prob
      > 1 → outcome happens more often than implied (underpriced)
      < 1 → outcome happens less often than implied (overpriced — classic LB bias)

    GET /api/bias?league=E0&method=multiplicative
    """
    if method not in ("multiplicative", "shin"):
        raise HTTPException(status_code=400, detail="method must be 'multiplicative' or 'shin'")
    return get_bias(db, league_code=league, method=method)


# ── Phase 2: FR-7 Margin tracker ─────────────────────────────────────────────

@app.get("/api/margins")
def margins(
    league: Optional[str] = None,
    season: Optional[str] = None,
    db: Session = Depends(get_db),
):
    """
    Average bookmaker margin per (bookmaker, league, season).

    GET /api/margins?league=E0&season=2324
    """
    return get_margins(db, league_code=league, season=season)


# ── Phase 2: FR-8 Opening vs. closing drift ──────────────────────────────────

@app.get("/api/drift-summary")
def drift_summary(
    league: Optional[str] = None,
    season: Optional[str] = None,
    db: Session = Depends(get_db),
):
    """
    Open-to-close drift (total variation distance) per (bookmaker, league, season).
    Pinnacle typically leads in drift — it moves first as sharp money arrives.

    GET /api/drift-summary?league=E0&season=2324
    """
    return get_drift_summary(db, league_code=league, season=season)


# ── Phase 3: FR-9/10/11 CLV + backtest ────────────────────────────────────────

class BacktestRequest(BaseModel):
    """Rule definition for POST /api/backtest. Mirrors BacktestRule defaults."""

    book: str = "Bet365"
    side: str = Field("any", pattern="^(H|D|A|any)$")
    ev_threshold: float = 0.02
    reference_book: str = "Pinnacle"
    devig_method: str = Field("multiplicative", pattern="^(multiplicative|shin)$")
    league: Optional[str] = None
    season: Optional[str] = None
    sizing: str = Field("flat", pattern="^(flat|kelly)$")
    stake: float = Field(1.0, gt=0)
    kelly_fraction: float = Field(0.25, gt=0, le=1)
    starting_bankroll: float = Field(100.0, gt=0)


@app.post("/api/backtest")
def backtest(req: BacktestRequest, db: Session = Depends(get_db)):
    """
    Run a betting rule against historical open/close odds and score closing-line
    value. Returns summary stats (ROI, hit rate, CLV, max drawdown), per-bet
    detail, the equity curve, and a CLV histogram.

    POST /api/backtest
      { "book": "Bet365", "side": "H", "ev_threshold": 0.03,
        "devig_method": "shin", "league": "E0" }
    """
    rule = BacktestRule(**req.model_dump())
    try:
        result = run_backtest(db, rule)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {
        "rule": result.rule,
        "summary": result.summary,
        "bets": result.bets,
        "equity_curve": result.equity_curve,
        "clv_histogram": result.clv_histogram,
    }


# ── Phase 4: FR-13 Drift Tape + FR-14 Steam feed ─────────────────────────────

@app.get("/api/live-matches")
def live_matches(league: Optional[str] = None, db: Session = Depends(get_db)):
    """
    Fixtures that have live intraday snapshots (the poller has captured them).
    Powers navigation to the Drift Tape.

    GET /api/live-matches?league=E0
    """
    return get_snapshot_matches(db, league_code=league)


@app.get("/api/match/{match_id}/drift")
def match_drift(match_id: int, db: Session = Depends(get_db)):
    """
    Drift Tape payload: per-(bookmaker, outcome) time series of odds and implied
    probability from open to kickoff, plus steam-move markers.

    GET /api/match/42/drift
    """
    data = get_match_drift(db, match_id)
    if data is None:
        raise HTTPException(status_code=404, detail="Match not found")
    return data


@app.get("/api/steam-feed")
def steam_feed(
    league: Optional[str] = None,
    limit: int = 50,
    db: Session = Depends(get_db),
):
    """
    Ranked feed of fixtures with recent sharp line moves. Sharp-book involvement
    ranks first, then the biggest single implied-prob jump, then recency.

    GET /api/steam-feed?league=E0&limit=25
    """
    return get_steam_feed(db, league_code=league, limit=limit)
