import { useEffect, useState } from 'react';
import { fetchBias } from '../api';
import BiasChart from '../charts/BiasChart';
import { useFilters } from '../FilterContext';

export default function BiasPage() {
  const { league, method } = useFilters();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  useEffect(() => {
    setLoading(true);
    setError(null);
    fetchBias({ league, method })
      .then(setData)
      .catch(e => setError(e.message))
      .finally(() => setLoading(false));
  }, [league, method]);

  return (
    <div>
      <h1 className="page-title">Favourite–Longshot Bias</h1>
      <p className="page-subtitle">
        Are longshots (low implied probability) systematically overpriced? An efficiency ratio
        below 1.0 means outcomes in that probability bucket happen less often than the fair
        implied probability suggests — the classic favourite–longshot bias pattern.
      </p>

      <div className="chart-card">
        {loading && <div className="empty-state">Loading…</div>}
        {error && <div className="empty-state" style={{ color: '#ef4444' }}>Error: {error}</div>}
        {!loading && !error && data && <BiasChart bins={data.bins} />}
      </div>

      {data?.bins?.length > 0 && (
        <div className="chart-card">
          <div className="chart-title">Bucket detail</div>
          <table>
            <thead>
              <tr>
                <th>Bucket centre</th>
                <th>Mean fair prob</th>
                <th>Actual frequency</th>
                <th>Efficiency ratio</th>
                <th>Observations</th>
              </tr>
            </thead>
            <tbody>
              {data.bins.map(b => (
                <tr key={b.bucket_center}>
                  <td>{(b.bucket_center * 100).toFixed(0)}%</td>
                  <td style={{ color: '#e2e8f0' }}>{(b.mean_fair_prob * 100).toFixed(1)}%</td>
                  <td style={{ color: '#e2e8f0' }}>{(b.actual_frequency * 100).toFixed(1)}%</td>
                  <td style={{
                    color: b.efficiency_ratio >= 1 ? '#22c55e' : '#f97316',
                    fontWeight: 600,
                  }}>
                    {b.efficiency_ratio?.toFixed(3) ?? '—'}
                  </td>
                  <td>{b.count.toLocaleString()}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <p className="disclaimer">
        Efficiency ratio = actual win rate ÷ mean de-vigged fair probability within each 10%
        implied-probability bucket. Values consistently below 1.0 for longshots confirm the
        favourite–longshot bias. This is a historical observation, not a betting recommendation.
      </p>
    </div>
  );
}
