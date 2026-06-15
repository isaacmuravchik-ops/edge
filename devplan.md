# EDGE — Betting-Market Efficiency Dashboard

**One-liner:** Treat football betting odds as a live financial market and visualize where it's wrong — line drift, mispricing, calibration, and closing-line value (CLV).

This is a market-microstructure research tool, *not* a betting product. The goal is to surface and visualize market (in)efficiency, the same way a quant desk studies order-book data. No claims of guaranteed profit anywhere in the UI.

---

## 1. The thesis

Bookmaker odds are a price. Like any market, that price moves as information and money arrive, it carries a margin (the "vig"), and it is sometimes wrong. This app answers:

- **How does the line move** from open to kickoff, and which moves are "steam" (sharp money)?
- **Is the market calibrated** — do 30%-implied outcomes actually happen ~30% of the time?
- **Where is the market biased** — e.g., the classic favorite–longshot bias?
- **Where is there value** — which soft books mis-price relative to the sharpest book's de-vigged fair price?
- **Can a rule beat the close** — i.e., produce positive closing-line value over thousands of matches?

---

## 2. Core concepts (glossary, so the spec is self-contained)

- **Decimal odds → implied probability:** `p_implied = 1 / decimal_odds`.
- **Overround / vig / margin:** sum of implied probs across all outcomes is > 1. The excess is the book's margin. Must be removed ("de-vigged") to get fair probabilities.
- **De-vig methods:** implement at least two — **multiplicative/proportional** (`p_fair = p_implied / sum(p_implied)`) and **Shin's method** (accounts for insider/informed money; gives more weight away from favorites). Showing the difference between methods is itself a feature.
- **Sharp vs. soft books:** treat **Pinnacle** as the sharp reference (low margin, high limits, fastest-moving line). Soft/recreational books (Bet365, William Hill, etc.) shade lines toward public bias. Mispricing = soft book price vs. Pinnacle de-vigged fair.
- **Closing-line value (CLV):** difference between the odds you "took" and the closing odds for the same selection. Consistently beating the close is the gold-standard proxy for genuine edge.
- **Steam move:** a sharp, sudden shortening of a line, usually originating at the sharp book and followed by soft books.
- **Favorite–longshot bias:** longshots are systematically overbet (worse returns), favorites underbet — a persistent, visualizable inefficiency.
- **Calibration / Brier score / log loss:** standard ways to measure whether implied probabilities match reality.

---

## 3. Data sources (the dual-source design)

The architecture deliberately splits across two sources because each does one job well.

### 3a. Historical layer — football-data.co.uk (free)
- Free CSVs, many leagues, ~20+ seasons. Includes **opening and closing** odds from multiple books in a single file (e.g. `B365H`/`B365CH` = Bet365 home open/close; `PSH`/`PSCH` = Pinnacle home open/close; plus `WHH`, `VCH`, etc.), and the match result.
- This powers everything that needs volume: calibration, favorite–longshot bias, margin analysis, opening-vs-closing CLV, and the backtest. **No scraping, no rate limits** — the dashboard is full of data on day one.
- Caveat: only gives open + close, *not* the full intraday path. Column availability varies by league/season — load defensively.

### 3b. Live layer — the-odds-api.com
- Polls upcoming fixtures across many books, returning current decimal odds. You snapshot it on a schedule to build your *own* intraday odds time-series from open to kickoff.
- This powers the unique stuff historical data can't: the animated **Drift Tape** and the **steam-move detector**.
- Caveat: free tier is limited (~500 req/mo). Budget it: capture **one league's** weekend fixtures, polling every 30–60 min in the final 24–48h before kickoff. Don't poll every minute or you'll burn the quota in a day.

> **Do NOT scrape OddsPortal.** It's JS-heavy, anti-scraped, and against ToS. football-data + the-odds-api cover everything cleanly.

---

## 4. Stack

- **Backend:** FastAPI (Python). Houses the ETL, the de-vig/efficiency math, and the backtest engine.
- **Data store:** Postgres (Supabase).
- **Scheduler:** the live poller as a cron worker (GitHub Actions cron or a small Render/Railway worker) — reuse the scheduled-job patterns from `dailybrief`.
- **Frontend:** React + **D3 / visx** for the custom visuals. Recharts is fine for simple bars but will *not* deliver the animated drift tape or the mispricing heatmap — D3/visx is the dataviz flex here.
- **Deploy:** Vercel (frontend) + Render/Railway (FastAPI) + Supabase (Postgres).

---

## 5. Data model (schema sketch)

```
leagues        (id, code, name, country)
teams          (id, league_id, name, aliases[])         -- aliases for cross-source name matching
matches        (id, league_id, season, kickoff_utc,
                home_team_id, away_team_id,
                result CHAR(1),                          -- 'H' | 'D' | 'A'
                home_goals, away_goals)
bookmakers     (id, name, kind)                          -- kind: 'sharp' | 'soft'

-- historical (football-data): one row per match/book with open+close 1X2
odds_open_close(match_id, bookmaker_id,
                open_h, open_d, open_a,
                close_h, close_d, close_a)

-- live (the-odds-api): intraday snapshots, one row per poll/outcome
odds_snapshots (id, match_id, bookmaker_id, captured_utc,
                outcome CHAR(1), decimal_odds,
                source TEXT)

-- derived
fair_probs     (match_id, bookmaker_id, method,          -- method: 'multiplicative' | 'shin'
                p_home, p_draw, p_away, margin)
```

Materialized views for the heavy aggregations (calibration bins, favorite–longshot buckets, CLV per strategy) so the frontend hits pre-computed endpoints.

**Name matching is the silent tax.** Team names differ across football-data and the-odds-api ("Man City" vs "Manchester City"). Build a `teams.aliases` resolver early and log unmatched names — this is the same class of problem as your league-member-matching work, so lean on that.

---

## 6. Signature visualizations

Ranked by impact. The first three are the portfolio screenshots.

1. **The Drift Tape (hero viz).** Animated time-series of one match's odds from open to kickoff. All three outcomes (H/D/A), multiple books overlaid, with a scrubber to replay the movement. Mark detected steam moves. This is the "watch the market breathe" moment.
2. **Calibration / reliability diagram.** De-vigged implied probability (x) vs. actual outcome frequency (y), binned in 5% buckets, against the perfect-calibration diagonal. Annotate Brier score / log loss. Instantly shows where the market is mis-calibrated.
3. **Favorite–longshot bias curve.** Actual-return (or actual/implied ratio) vs. implied-probability bucket. The recognizable downward curve — longshots lose more than the odds imply. Anyone with markets intuition reads this in two seconds.
4. **CLV distribution + scatter.** For a chosen strategy, histogram of CLV with a line at zero (mass to the right = beating the close), plus a scatter of price-taken vs. closing price.
5. **Sharp-vs-soft mispricing heatmap.** Grid of fixtures × bookmakers, each cell colored by EV vs. Pinnacle de-vigged fair. Hot cells = value. Filterable by league/date.
6. **Steam-move feed.** Live-ish ranked list of fixtures whose line moved most sharply in the last poll window — the actionable, fun connection to the live layer.
7. **Margin tracker.** How vig varies by book, league, and over time — the simple "who's cheapest" view.

---

## 7. Analytics / methods to implement

- **De-vig:** multiplicative + Shin; expose method as a toggle.
- **Calibration:** binned reliability, Brier score, log loss, expected calibration error.
- **Favorite–longshot regression** across implied-prob buckets.
- **CLV engine:** align a "taken" price to the closing price for the same selection (football-data gives both directly via open/close columns).
- **Backtest engine:** given a rule (e.g. *bet when soft-book EV vs. Pinnacle fair > threshold*), simulate bankroll and report ROI, yield, hit rate, CLV, max drawdown. Optional Kelly sizing.
- **Steam detector:** flag snapshots where a line shortens beyond a magnitude/velocity threshold within a window.

---

## 8. Phased roadmap (tickets)

**Phase 1 — Historical pipeline + de-vig core**
- FR-1: football-data CSV loader for N leagues/seasons → `matches`, `odds_open_close`.
- FR-2: team-name alias resolver; log unmatched.
- FR-3: implied-prob + multiplicative de-vig + margin → `fair_probs`.
- FR-4: Shin de-vig as a second method.

**Phase 2 — Efficiency dashboard (ships as a complete product)**
- FR-5: calibration diagram + Brier/log-loss endpoint and view.
- FR-6: favorite–longshot bias curve.
- FR-7: margin tracker (by book / league / season).
- FR-8: opening-vs-closing comparison view.

**Phase 3 — CLV + backtest (the centerpiece)**
- FR-9: backtest engine with configurable rule + bankroll sim.
- FR-10: CLV distribution + scatter.
- FR-11: strategy stats panel (ROI, yield, drawdown, CLV).

**Phase 4 — Live drift-capture layer**
- FR-12: the-odds-api poller on schedule → `odds_snapshots` (quota-budgeted).
- FR-13: the animated Drift Tape.
- FR-14: steam-move detector + feed.

**Phase 5 — Sharp-vs-soft + polish**
- FR-15: mispricing heatmap (EV vs. Pinnacle fair).
- FR-16: filters (league/season/date/book), team pages, landing page.
- FR-17: per-match AI blurb narrating the line movement (reuse the Claude API setup from your other repos).

**Phase 6 — Stretch**
- FR-18: extend beyond 1X2 to over/under or Asian handicap.
- FR-19: multi-sport.
- FR-20: "paper-trading" mode that tracks live CLV of your own logged picks.

---

## 9. Risks & honest caveats

- **API quota:** the live layer will eat the free tier fast. Scope it tightly (one league, sparse polling near kickoff). The historical layer should carry most of the dashboard.
- **De-vig is a modeling choice** with no single right answer — show multiple methods rather than asserting one.
- **Backtested CLV ≠ future edge.** Historical "beating the close" risks lookahead and overfitting. State this plainly in the UI; frame it as research, not a system.
- **Column gaps** in football-data vary by league/season — load defensively and surface coverage.
- **Framing:** keep it as a market-efficiency *study*. No "guaranteed profit," no encouragement to bet. This keeps it clean as a portfolio piece and is the honest version anyway.

---

## 10. Why this is a strong portfolio piece

It demonstrates, in one repo: a real **data pipeline** (multi-source ETL with messy reconciliation), **quantitative methods** (de-vigging, calibration, backtesting), **custom dataviz** (D3/visx, animation, heatmaps), and a **scheduled live system** — across the finance×tech×sports intersection that is your whole narrative. It's the most quant-flavored thing on the GitHub, and almost nobody has it.