import { useEffect, useState } from 'react';
import { useParams, Link } from 'react-router-dom';
import { fetchMatchDrift } from '../api';
import DriftTape from '../charts/DriftTape';

const OUTCOME_LABEL = { H: 'Home', D: 'Draw', A: 'Away' };

export default function MatchDriftPage() {
  const { id } = useParams();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [metric, setMetric] = useState('prob');

  useEffect(() => {
    setLoading(true);
    setError(null);
    fetchMatchDrift(id)
      .then(setData)
      .catch(e => setError(e.message))
      .finally(() => setLoading(false));
  }, [id]);

  const markers = data?.steam_markers || [];

  return (
    <div>
      <p style={{ marginBottom: '0.75rem' }}>
        <Link to="/steam" style={{ color: '#38bdf8', fontSize: '0.85rem', textDecoration: 'none' }}>
          ← Back to steam feed
        </Link>
      </p>

      <h1 className="page-title">
        {data ? `${data.home_team} vs ${data.away_team}` : 'Drift Tape'}
      </h1>
      <p className="page-subtitle">
        Intraday line movement from opening capture to kickoff. Each line is one book's
        implied probability for an outcome; sharp books are bold, soft books dashed.
        Press play to replay the market — steam moves flash in green as the head reaches them.
      </p>

      {data && (
        <div className="stat-grid">
          <div className="stat-card">
            <div className="stat-value">{data.snapshot_count.toLocaleString()}</div>
            <div className="stat-label">Snapshots</div>
          </div>
          <div className="stat-card">
            <div className="stat-value">{new Set((data.series || []).map(s => s.bookmaker)).size}</div>
            <div className="stat-label">Books tracked</div>
          </div>
          <div className="stat-card">
            <div className="stat-value" style={{ color: markers.length ? '#22c55e' : '#475569' }}>
              {markers.length}
            </div>
            <div className="stat-label">Steam moves</div>
          </div>
          <div className="stat-card">
            <div className="stat-value" style={{ fontSize: '0.95rem' }}>
              {data.kickoff_utc ? new Date(data.kickoff_utc).toLocaleString() : '—'}
            </div>
            <div className="stat-label">Kickoff</div>
          </div>
        </div>
      )}

      <div className="chart-card">
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '1rem' }}>
          <div className="chart-title" style={{ margin: 0 }}>Line movement</div>
          <div className="method-group" style={{ display: 'flex', border: '1px solid #334155', borderRadius: 4, overflow: 'hidden' }}>
            {[['prob', 'Implied prob'], ['odds', 'Decimal odds']].map(([v, label]) => (
              <button
                key={v}
                onClick={() => setMetric(v)}
                className={metric === v ? 'active' : ''}
                style={{
                  background: metric === v ? '#0284c7' : '#0f172a',
                  color: metric === v ? '#fff' : '#94a3b8',
                  border: 'none', padding: '0.3rem 0.75rem', fontSize: '0.85rem', cursor: 'pointer',
                }}
              >
                {label}
              </button>
            ))}
          </div>
        </div>

        {loading && <div className="empty-state">Loading…</div>}
        {error && <div className="empty-state" style={{ color: '#ef4444' }}>Error: {error}</div>}
        {!loading && !error && data && <DriftTape data={data} metric={metric} />}
      </div>

      {markers.length > 0 && (
        <div className="chart-card">
          <div className="chart-title">Detected steam moves</div>
          <table>
            <thead>
              <tr>
                <th>Time</th><th>Book</th><th>Type</th><th>Outcome</th>
                <th>Odds move</th><th>Δ implied</th>
              </tr>
            </thead>
            <tbody>
              {[...markers].sort((a, b) => b.delta_prob - a.delta_prob).map((mk, i) => (
                <tr key={i}>
                  <td>{new Date(mk.t).toLocaleString()}</td>
                  <td style={{ color: '#e2e8f0', fontWeight: 500 }}>{mk.bookmaker}</td>
                  <td><span className={`badge badge-${mk.kind}`}>{mk.kind}</span></td>
                  <td>{OUTCOME_LABEL[mk.outcome] || mk.outcome}</td>
                  <td>{mk.from_odds.toFixed(2)} → {mk.to_odds.toFixed(2)}</td>
                  <td style={{ color: '#22c55e', fontWeight: 600 }}>
                    +{(mk.delta_prob * 100).toFixed(1)}%
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <p className="disclaimer">
        A steam move flags a sharp shortening of the line (implied probability jumping
        &gt; 3% in one polling window). Sharp moves at Pinnacle are the cleanest signal of
        informed money. This is a research visualization — it does not imply that following
        these moves is profitable.
      </p>
    </div>
  );
}
