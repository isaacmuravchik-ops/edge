import { useEffect, useState } from 'react';
import { fetchMargins } from '../api';
import MarginChart from '../charts/MarginChart';
import { useFilters } from '../FilterContext';

export default function MarginsPage() {
  const { league, season } = useFilters();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  useEffect(() => {
    setLoading(true);
    setError(null);
    fetchMargins({ league, season })
      .then(setData)
      .catch(e => setError(e.message))
      .finally(() => setLoading(false));
  }, [league, season]);

  const pinnacleRow = data?.find(r => r.bookmaker === 'Pinnacle');
  const maxMarginRow = data?.reduce((a, b) => (a?.avg_margin ?? 0) > (b?.avg_margin ?? 0) ? a : b, null);

  return (
    <div>
      <h1 className="page-title">Margin Tracker</h1>
      <p className="page-subtitle">
        Average bookmaker vig (overround) — the percentage taken from every unit staked.
        Pinnacle runs the tightest margins. Higher margin = more expensive to bet with.
      </p>

      {data && (
        <div className="stat-grid">
          {pinnacleRow && (
            <div className="stat-card">
              <div className="stat-value" style={{ color: '#22c55e' }}>
                {((pinnacleRow.avg_margin ?? 0) * 100).toFixed(2)}%
              </div>
              <div className="stat-label">Pinnacle avg margin</div>
            </div>
          )}
          {maxMarginRow && maxMarginRow.bookmaker !== 'Pinnacle' && (
            <div className="stat-card">
              <div className="stat-value" style={{ color: '#f97316' }}>
                {((maxMarginRow.avg_margin ?? 0) * 100).toFixed(2)}%
              </div>
              <div className="stat-label">{maxMarginRow.bookmaker} (highest)</div>
            </div>
          )}
          <div className="stat-card">
            <div className="stat-value">{[...new Set(data.map(r => r.bookmaker))].length}</div>
            <div className="stat-label">Books tracked</div>
          </div>
        </div>
      )}

      <div className="chart-card">
        <div className="chart-title">Average margin by bookmaker (all leagues / seasons)</div>
        {loading && <div className="empty-state">Loading…</div>}
        {error && <div className="empty-state" style={{ color: '#ef4444' }}>Error: {error}</div>}
        {!loading && !error && data && <MarginChart data={data} />}
      </div>

      {data && data.length > 0 && (
        <div className="chart-card">
          <div className="chart-title">Breakdown by league & season</div>
          <table>
            <thead>
              <tr>
                <th>Book</th>
                <th>League</th>
                <th>Season</th>
                <th>Avg margin</th>
                <th>Matches</th>
              </tr>
            </thead>
            <tbody>
              {data.map((row, i) => (
                <tr key={i}>
                  <td style={{ color: '#e2e8f0', fontWeight: 500 }}>{row.bookmaker}</td>
                  <td>{row.league_name}</td>
                  <td>{row.season}</td>
                  <td style={{ color: '#38bdf8', fontWeight: 600 }}>
                    {row.avg_margin != null ? `${(row.avg_margin * 100).toFixed(2)}%` : '—'}
                  </td>
                  <td>{row.n_matches.toLocaleString()}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
