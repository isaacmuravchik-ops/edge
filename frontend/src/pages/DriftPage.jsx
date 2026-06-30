import { useEffect, useState } from 'react';
import { fetchDrift } from '../api';
import DriftChart from '../charts/DriftChart';
import { useFilters } from '../FilterContext';

export default function DriftPage() {
  const { league, season } = useFilters();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  useEffect(() => {
    setLoading(true);
    setError(null);
    fetchDrift({ league, season })
      .then(setData)
      .catch(e => setError(e.message))
      .finally(() => setLoading(false));
  }, [league, season]);

  const pinnacleRow = data && [...data].sort((a, b) => b.avg_drift - a.avg_drift)
    .find(r => r.bookmaker === 'Pinnacle');
  const mostDrift = data && [...data].sort((a, b) => b.avg_drift - a.avg_drift)[0];

  return (
    <div>
      <h1 className="page-title">Opening vs. Closing Drift</h1>
      <p className="page-subtitle">
        How much do odds move from opening line to kickoff? Drift is measured as the L1/2
        total variation distance between the normalised open and close distributions.
        Pinnacle typically leads — it's where sharp money arrives first.
      </p>

      {data && (
        <div className="stat-grid">
          {pinnacleRow && (
            <div className="stat-card">
              <div className="stat-value" style={{ color: '#22c55e' }}>
                {(pinnacleRow.avg_drift * 100).toFixed(2)}%
              </div>
              <div className="stat-label">Pinnacle avg drift</div>
            </div>
          )}
          {mostDrift && mostDrift.bookmaker !== 'Pinnacle' && (
            <div className="stat-card">
              <div className="stat-value" style={{ color: '#38bdf8' }}>
                {(mostDrift.avg_drift * 100).toFixed(2)}%
              </div>
              <div className="stat-label">{mostDrift.bookmaker} (most drift)</div>
            </div>
          )}
          <div className="stat-card">
            <div className="stat-value">{[...new Set(data.map(r => r.bookmaker))].length}</div>
            <div className="stat-label">Books tracked</div>
          </div>
        </div>
      )}

      <div className="chart-card">
        <div className="chart-title">Average drift by bookmaker</div>
        {loading && <div className="empty-state">Loading…</div>}
        {error && <div className="empty-state" style={{ color: '#ef4444' }}>Error: {error}</div>}
        {!loading && !error && data && <DriftChart data={data} />}
      </div>

      {data && data.length > 0 && (
        <div className="chart-card">
          <div className="chart-title">Breakdown by league & season</div>
          <table>
            <thead>
              <tr>
                <th>Book</th>
                <th>Type</th>
                <th>League</th>
                <th>Season</th>
                <th>Avg drift</th>
                <th>Matches</th>
              </tr>
            </thead>
            <tbody>
              {[...data].sort((a, b) => b.avg_drift - a.avg_drift).map((row, i) => (
                <tr key={i}>
                  <td style={{ color: '#e2e8f0', fontWeight: 500 }}>{row.bookmaker}</td>
                  <td>
                    <span className={`badge badge-${row.kind}`}>{row.kind}</span>
                  </td>
                  <td>{row.league_name}</td>
                  <td>{row.season}</td>
                  <td style={{ color: '#38bdf8', fontWeight: 600 }}>
                    {(row.avg_drift * 100).toFixed(2)}%
                  </td>
                  <td>{row.n_matches.toLocaleString()}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <p className="disclaimer">
        Drift = (L1 total variation distance) / 2 between the normalised open and close
        probability distributions. High Pinnacle drift relative to soft books is consistent
        with Pinnacle being the price-setter: sharp money moves Pinnacle first, and soft books
        follow. This is a research metric — it does not imply profitability.
      </p>
    </div>
  );
}
