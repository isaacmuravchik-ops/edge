# EDGE — Betting-Market Efficiency Dashboard

**What this is:** A market-microstructure research tool that treats football betting odds as a live financial market. Visualizes line drift, mispricing, calibration, and closing-line value (CLV). Not a betting product — a quant research dashboard.

---

## Developer Setup

```bash
# 1. Copy env and fill in Supabase URL
cp .env.example .env

# 2. Install Python deps (Python 3.12+ required)
pip install -r backend/requirements.txt

# 3. Run Alembic migration to create all tables
alembic upgrade head

# 4. Load historical data (downloads CSVs from football-data.co.uk)
python -m backend.etl.load_historical

# 5. Compute fair probabilities
python -m backend.analytics.populate_fair_probs

# 6. Start the API server
uvicorn backend.main:app --reload
# → http://localhost:8000/health
# → http://localhost:8000/docs
```

**Commit discipline:** commit after each working checkpoint — scaffold, ETL load, fair-probs pass, and each new API route. Run the smoke-test imports before every commit.

---

## Stack

- **Backend:** FastAPI (Python)
- **Database:** Postgres (Supabase)
- **Scheduler:** GitHub Actions cron (for the-odds-api poller)
- **Frontend:** React + D3/visx (D3 is required — Recharts cannot do the Drift Tape or mispricing heatmap)
- **Deploy:** Vercel (frontend) + Render/Railway (FastAPI) + Supabase (Postgres)

---

## Data Sources

| Layer | Source | What it powers |
|---|---|---|
| Historical | football-data.co.uk CSVs | Calibration, favorite-longshot bias, margin analysis, CLV backtest |
| Live | the-odds-api.com | Drift Tape animation, steam-move detector |

**Key constraint:** the-odds-api free tier is ~500 req/month. Scope live polling to one league, every 30–60 min in the final 24–48h before kickoff only.

---

## Database Schema

```sql
leagues        (id, code, name, country)
teams          (id, league_id, name, aliases[])
matches        (id, league_id, season, kickoff_utc, home_team_id, away_team_id,
                result CHAR(1), home_goals, away_goals)
bookmakers     (id, name, kind)   -- kind: 'sharp' | 'soft'

-- historical: open + close per match/book
odds_open_close(match_id, bookmaker_id, open_h, open_d, open_a, close_h, close_d, close_a)

-- live: intraday snapshots from the-odds-api
odds_snapshots (id, match_id, bookmaker_id, captured_utc, outcome CHAR(1), decimal_odds, source TEXT)

-- derived (populated by background job)
fair_probs     (match_id, bookmaker_id, method, p_home, p_draw, p_away, margin)
-- method: 'multiplicative' | 'shin'
```

Use **materialized views** for calibration bins, favorite-longshot buckets, and CLV aggregations — the frontend hits pre-computed endpoints, never raw row scans.

---

## De-vig Math (reference)

- **Implied prob:** `p = 1 / decimal_odds`
- **Multiplicative de-vig:** `p_fair = p_implied / sum(p_implied)` for all outcomes
- **Shin method:** iterative, accounts for informed betting; weights away from favorites. Implement as a second method exposed via a toggle.
- **Margin:** `sum(p_implied) - 1`
- **Pinnacle** is the sharp reference book. Mispricing = soft book price vs. Pinnacle de-vigged fair.

---

## Phase 1 — Historical Pipeline + De-vig Core

**Goal:** Load football-data CSVs into Postgres and compute fair probabilities. Everything downstream depends on this.

### Tasks

1. **Project scaffold**
   - `backend/` FastAPI app skeleton with health endpoint
   - `frontend/` Create React App or Vite with D3/visx installed
   - Supabase project created, connection string in `.env`
   - `alembic` for migrations

2. **FR-1: CSV loader** (`backend/etl/load_historical.py`)
   - Download CSVs from football-data.co.uk for target leagues/seasons
   - Parse defensively — column availability varies by league/season; log missing columns, don't crash
   - Upsert into `leagues`, `teams`, `matches`, `odds_open_close`
   - Target leagues to start: Premier League (E0), La Liga (SP1), Bundesliga (D1)

3. **FR-2: Team alias resolver** (`backend/etl/alias_resolver.py`)
   - `teams.aliases` is a Postgres array; match incoming names against it
   - Log unmatched team names to a `name_matching_errors` table — don't silently drop rows
   - This is the same problem as league-member-matching; reuse that approach

4. **FR-3: Multiplicative de-vig** (`backend/analytics/devig.py`)
   - Compute `fair_probs` rows for method `'multiplicative'`
   - Populate via a background job that runs after each CSV load

5. **FR-4: Shin de-vig** (same file, second function)
   - Implement Shin's iterative method
   - Populate `fair_probs` rows for method `'shin'`
   - Expose comparison endpoint: `/api/devig-compare?match_id=X` returns both methods side by side

### Acceptance criteria
- Can load 3 leagues × 5 seasons without crashes
- `fair_probs` populated for all loaded matches
- Unmatched team names are logged, not silently dropped

---

## Phase 2 — Efficiency Dashboard (ships as a complete product)

**Goal:** Four analytics views using only historical data. This phase ships as a usable, standalone dashboard.

### Tasks

1. **FR-5: Calibration diagram** (`/calibration`)
   - Materialized view: bin de-vigged implied probs into 5% buckets, compute actual outcome rate per bin
   - FastAPI endpoint: `/api/calibration?league=E0&method=multiplicative`
   - D3 reliability diagram: x = implied prob, y = actual frequency, reference diagonal
   - Annotate Brier score and log loss in the chart header

2. **FR-6: Favorite-longshot bias curve** (`/bias`)
   - Bucket matches by implied-prob range, compute actual return (or actual/implied ratio) per bucket
   - D3 line chart: x = implied prob bucket, y = return ratio
   - Expected shape: downward slope — longshots underperform their implied odds

3. **FR-7: Margin tracker** (`/margins`)
   - Aggregate average margin per bookmaker, league, season
   - Simple bar/line chart (Recharts OK here)
   - Filterable by league and season

4. **FR-8: Opening vs. closing comparison** (`/drift-summary`)
   - For each match: compute open-to-close probability shift per book
   - Table or scatter: which books move most, which are stickiest
   - Highlight moves where soft book converged toward Pinnacle (evidence of sharp money)

### Acceptance criteria
- All four views load from real data with no placeholder state
- Calibration diagram shows recognizable sigmoid deviation from diagonal
- Method toggle (multiplicative / Shin) propagates across all views

---

## Phase 3 — CLV + Backtest Engine

**Goal:** The analytical centerpiece — simulate a strategy rule and measure whether it beats the closing line.

### Tasks

1. **FR-9: Backtest engine** (`backend/analytics/backtest.py`)
   - Input: a rule definition (e.g. `{"book": "B365", "side": "H", "ev_threshold": 0.03}`)
   - For each match matching the rule: record `price_taken` (open) and `closing_price` (close from football-data)
   - Compute CLV per bet: `clv = price_taken - closing_price` (in fair-prob space after de-vig)
   - Simulate flat-stake bankroll; report ROI, yield, hit rate, max drawdown
   - Optional: Kelly-fraction sizing

2. **FR-10: CLV distribution + scatter** (`/clv`)
   - Histogram of CLV values, reference line at 0 (mass right of 0 = beating the close)
   - Scatter: x = price taken, y = closing price, reference diagonal
   - D3 for both

3. **FR-11: Strategy stats panel**
   - Summary card: ROI, yield, hit rate, total bets, CLV mean, max drawdown
   - Show alongside the CLV charts
   - Warn in the UI: "Historical CLV does not guarantee future edge — this is a research tool."

### Acceptance criteria
- Backtest runs end-to-end for a test rule in under 2 seconds for 5 seasons of data
- CLV histogram renders with actual distribution shape (not uniform)
- Disclaimer visible on the page

---

## Phase 4 — Live Drift-Capture Layer

**Goal:** Intraday odds snapshots from the-odds-api enabling the hero visualization.

### Tasks

1. **FR-12: the-odds-api poller** (`backend/poller/poll_odds.py`)
   - GitHub Actions cron: run every 30 min, 48h before each weekend fixture
   - Fetch odds for target league (one league only to stay within free-tier quota)
   - Match to `matches` via team alias resolver (same FR-2 logic)
   - Insert into `odds_snapshots`
   - Log quota usage; alert if approaching limit

2. **FR-13: Animated Drift Tape** (`/match/:id/drift`)
   - D3 multi-line chart: x = time from open to kickoff, y = decimal odds (or implied prob)
   - Three outcome lines (H/D/A) per book, multiple books overlaid
   - Scrubber to replay line movement
   - Steam-move markers overlaid (from FR-14)
   - This is the hero visualization — allocate extra polish time

3. **FR-14: Steam-move detector** (`backend/analytics/steam.py`)
   - For each consecutive pair of snapshots: flag if a line shortens by > threshold within a window
   - Configurable threshold (default: Pinnacle line moves > 3% implied prob in one polling window)
   - Write detected moves to a `steam_moves` table
   - `/steam-feed` endpoint: ranked list of fixtures with recent sharp moves

### Acceptance criteria
- Poller runs without errors on a GitHub Actions schedule
- Drift Tape animates smoothly for a match with at least 10 snapshots
- Steam feed shows at least one move per weekend fixture set

---

## Phase 5 — Sharp-vs-Soft Heatmap + Polish

**Goal:** The mispricing heatmap and all filter/navigation polish to complete the dashboard.

### Tasks

1. **FR-15: Mispricing heatmap** (`/heatmap`)
   - Grid: fixtures (rows) × bookmakers (columns)
   - Cell value: EV = `soft_book_fair_prob - pinnacle_fair_prob` (positive = value vs. Pinnacle)
   - D3 heatmap with diverging color scale (red = negative EV, green = positive)
   - Filterable by league and date range

2. **FR-16: Filters + navigation**
   - Global filter bar: league, season, date range, bookmaker
   - Team pages: match history with odds for a single team
   - Landing page with project description and data coverage summary
   - Route structure: `/`, `/calibration`, `/bias`, `/margins`, `/clv`, `/heatmap`, `/steam`, `/match/:id`

3. **FR-17: Per-match AI blurb** (optional, do last)
   - Call Claude API to generate a 2–3 sentence narrative of the line movement for a given match
   - Cache the response in Postgres — don't re-call for the same match
   - Reuse the Claude API setup pattern from other repos in this workspace

### Acceptance criteria
- Heatmap loads and is visually scannable for 20+ fixtures
- All pages respond to league/season filter changes
- No broken routes

---

## Phase 6 — Stretch Goals

Do not start these until Phases 1–5 are deployed and stable.

- **FR-18:** Over/under and Asian handicap odds (beyond 1X2)
- **FR-19:** Multi-sport (start with tennis or basketball — football-data equivalents exist)
- **FR-20:** Paper-trading mode — log your own picks and track live CLV

---

## Key Implementation Notes

### Name matching
Team names differ between football-data ("Man City") and the-odds-api ("Manchester City"). Build `teams.aliases` early (Phase 1) — every later phase depends on it. Log every unmatched name; fix them by adding aliases, not by hardcoding string replacements.

### Materialized views
Calibration and favorite-longshot aggregations are expensive. Create Postgres materialized views and refresh them after each ETL run. The API layer should query the view, not compute on demand.

### API quota discipline
The-odds-api free tier is ~500 req/month. Budget explicitly: one league, poll every 30–60 min, 48h window only = ~96 requests per weekend. Leave headroom for reruns. If the quota is exhausted, the live layer goes dark but the historical dashboard still works.

### Framing in the UI
Every page with CLV or backtest results must include a visible disclaimer that historical CLV is a research metric, not a profit guarantee. This is both honest and keeps the project clean as a portfolio piece.

### Column gaps in football-data
Not every league/season has every bookmaker's odds column. Load defensively: check column existence before reading, log gaps in a coverage table, surface coverage info on the landing page.
