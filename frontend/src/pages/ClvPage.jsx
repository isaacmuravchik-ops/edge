import { useEffect, useState } from 'react';
import { runBacktest } from '../api';
import { useFilters } from '../FilterContext';
import ClvHistogram from '../charts/ClvHistogram';
import ClvScatter from '../charts/ClvScatter';
import EquityCurve from '../charts/EquityCurve';

const SIDES = [
  { value: 'any', label: 'Any (H/D/A)' },
  { value: 'H', label: 'Home' },
  { value: 'D', label: 'Draw' },
  { value: 'A', label: 'Away' },
];

const pct = (v) => (v == null ? '—' : `${(v * 100).toFixed(2)}%`);
const signed = (v) => (v == null ? '—' : `${v >= 0 ? '+' : ''}${(v * 100).toFixed(2)}%`);

export default function ClvPage() {
  const { league, season, method } = useFilters();

  const [book, setBook] = useState('Bet365');
  const [side, setSide] = useState('any');
  const [evThreshold, setEvThreshold] = useState(0.02);
  const [sizing, setSizing] = useState('flat');
  const [books, setBooks] = useState([]);

  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  useEffect(() => {
    fetch('/api/bookmakers').then(r => r.json())
      .then(bs => setBooks(bs.filter(b => b.kind === 'soft')))
      .catch(() => {});
  }, []);

  function run() {
    setLoading(true);
    setError(null);
    runBacktest({
      book, side, ev_threshold: Number(evThreshold),
      devig_method: method, league: league || null, season: season || null,
      sizing,
    })
      .then(setData)
      .catch(e => setError(e.message))
      .finally(() => setLoading(false));
  }

  // Auto-run on mount and whenever global filters/method change.
  useEffect(() => { run(); /* eslint-disable-next-line */ }, [league, season, method]);

  const s = data?.summary;
  const roiPositive = s?.roi != null && s.roi > 0;

  return (
    <div>
      <h1 className="page-title">CLV &amp; Backtest</h1>
      <p className="page-subtitle">
        Bet a soft book's <em>opening</em> price whenever it carries positive EV versus
        Pinnacle's de-vigged fair probability, then score the result against the close.
        Consistently beating the closing line is the strongest available proxy for genuine edge.
      </p>

      {/* ── Rule builder ── */}
      <div className="chart-card">
        <div className="chart-title">Strategy rule</div>
        <div className="rule-bar">
          <div className="rule-field">
            <label>Bet at book</label>
            <select value={book} onChange={e => setBook(e.target.value)}>
              {books.length === 0 && <option value="Bet365">Bet365</option>}
              {books.map(b => <option key={b.id} value={b.name}>{b.name}</option>)}
            </select>
          </div>
          <div className="rule-field">
            <label>Side</label>
            <select value={side} onChange={e => setSide(e.target.value)}>
              {SIDES.map(o => <option key={o.value} value={o.value}>{o.label}</option>)}
            </select>
          </div>
          <div className="rule-field">
            <label>EV threshold: {(evThreshold * 100).toFixed(1)}%</label>
            <input
              type="range" min="0" max="0.15" step="0.005"
              value={evThreshold} onChange={e => setEvThreshold(e.target.value)}
            />
          </div>
          <div className="rule-field">
            <label>Sizing</label>
            <div className="method-group">
              <button className={sizing === 'flat' ? 'active' : ''} onClick={() => setSizing('flat')}>Flat</button>
              <button className={sizing === 'kelly' ? 'active' : ''} onClick={() => setSizing('kelly')}>Kelly</button>
            </div>
          </div>
          <button className="run-btn" onClick={run} disabled={loading}>
            {loading ? 'Running…' : 'Run backtest'}
          </button>
        </div>
        <p style={{ fontSize: '0.78rem', color: '#64748b', marginTop: '0.75rem' }}>
          Fair prob from <strong>Pinnacle</strong> ({method}) at open · league/season from the global filter above.
        </p>
      </div>

      {error && <div className="empty-state" style={{ color: '#ef4444' }}>Error: {error}</div>}

      {/* ── FR-11: Strategy stats panel ── */}
      {s && (
        <div className="stat-grid">
          <div className="stat-card">
            <div className="stat-value" style={{ color: roiPositive ? '#22c55e' : '#ef4444' }}>{signed(s.roi)}</div>
            <div className="stat-label">ROI / Yield</div>
          </div>
          <div className="stat-card">
            <div className="stat-value" style={{ color: s.clv_mean_pct >= 0 ? '#22c55e' : '#ef4444' }}>{signed(s.clv_mean_pct)}</div>
            <div className="stat-label">Mean CLV</div>
          </div>
          <div className="stat-card">
            <div className="stat-value">{pct(s.pct_beat_close)}</div>
            <div className="stat-label">Beat the close</div>
          </div>
          <div className="stat-card">
            <div className="stat-value">{pct(s.hit_rate)}</div>
            <div className="stat-label">Hit rate</div>
          </div>
          <div className="stat-card">
            <div className="stat-value">{s.total_bets?.toLocaleString() ?? '—'}</div>
            <div className="stat-label">Total bets</div>
          </div>
          <div className="stat-card">
            <div className="stat-value" style={{ color: '#f59e0b' }}>{pct(s.max_drawdown)}</div>
            <div className="stat-label">Max drawdown</div>
          </div>
          <div className="stat-card">
            <div className="stat-value">{s.final_bankroll?.toFixed(1) ?? '—'}</div>
            <div className="stat-label">Final bankroll</div>
          </div>
          <div className="stat-card">
            <div className="stat-value">{s.profit != null ? `${s.profit >= 0 ? '+' : ''}${s.profit.toFixed(1)}u` : '—'}</div>
            <div className="stat-label">Net profit</div>
          </div>
        </div>
      )}

      {/* ── FR-10: CLV distribution ── */}
      <div className="chart-card">
        <div className="chart-title">CLV distribution — mass right of break-even means beating the close</div>
        {loading && <div className="empty-state">Running backtest…</div>}
        {!loading && data && <ClvHistogram bins={data.clv_histogram} meanPct={s?.clv_mean_pct} />}
      </div>

      {/* ── FR-10: price-taken vs close scatter ── */}
      {!loading && data?.bets?.length > 0 && (
        <div className="chart-card">
          <div className="chart-title">Price taken vs. closing price — green points beat the close</div>
          <ClvScatter bets={data.bets} />
        </div>
      )}

      {/* ── Bankroll equity curve ── */}
      {!loading && data?.equity_curve?.length > 1 && (
        <div className="chart-card">
          <div className="chart-title">
            Bankroll equity curve — {sizing === 'kelly' ? 'fractional-Kelly' : 'flat'} staking
          </div>
          <EquityCurve curve={data.equity_curve} startingBankroll={s?.starting_bankroll} />
        </div>
      )}

      <p className="disclaimer">
        <strong>Historical CLV does not guarantee future edge — this is a research tool, not a betting product.</strong>{' '}
        Backtests take the opening price at the selected soft book against Pinnacle's opening fair
        probability (no look-ahead in the bet decision) and settle on the actual result. Closing-line
        value is a diagnostic of price quality, not a profit forecast; real-world execution, limits,
        and line availability are not modelled.
      </p>
    </div>
  );
}
