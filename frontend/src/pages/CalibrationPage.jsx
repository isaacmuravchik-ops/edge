import { useEffect, useState } from 'react';
import { fetchCalibration } from '../api';
import CalibrationChart from '../charts/CalibrationChart';
import { useFilters } from '../FilterContext';

export default function CalibrationPage() {
  const { league, method } = useFilters();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  useEffect(() => {
    setLoading(true);
    setError(null);
    fetchCalibration({ league, method })
      .then(setData)
      .catch(e => setError(e.message))
      .finally(() => setLoading(false));
  }, [league, method]);

  return (
    <div>
      <h1 className="page-title">Calibration Diagram</h1>
      <p className="page-subtitle">
        How well do de-vigged implied probabilities match actual outcome frequencies?
        Each circle is a 5% probability bin — size reflects observation count.
        Points on the diagonal indicate perfect calibration.
      </p>

      {data && (
        <div className="stat-grid">
          <div className="stat-card">
            <div className="stat-value">{data.brier_score ?? '—'}</div>
            <div className="stat-label">Brier Score</div>
          </div>
          <div className="stat-card">
            <div className="stat-value">{data.log_loss ?? '—'}</div>
            <div className="stat-label">Log Loss</div>
          </div>
          <div className="stat-card">
            <div className="stat-value">{data.n?.toLocaleString() ?? '—'}</div>
            <div className="stat-label">Observations</div>
          </div>
          <div className="stat-card">
            <div className="stat-value">{data.bins?.length ?? '—'}</div>
            <div className="stat-label">Filled Bins</div>
          </div>
        </div>
      )}

      <div className="chart-card">
        {loading && <div className="empty-state">Loading…</div>}
        {error && <div className="empty-state" style={{ color: '#ef4444' }}>Error: {error}</div>}
        {!loading && !error && data && (
          <CalibrationChart
            bins={data.bins}
            brierScore={data.brier_score}
            logLoss={data.log_loss}
            n={data.n}
          />
        )}
      </div>

      <p className="disclaimer">
        The calibration diagram uses de-vigged closing probabilities aggregated across all
        bookmakers and selected leagues. Brier score: lower is better (0 = perfect, 0.33 = random
        for 3-outcome markets). Log loss penalises extreme miscalibration more heavily.
      </p>
    </div>
  );
}
