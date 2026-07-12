import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { fetchSteamFeed, fetchLiveMatches } from '../api';
import { useFilters } from '../FilterContext';

const OUTCOME_LABEL = { H: 'Home', D: 'Draw', A: 'Away' };

function fmtKO(iso) {
  return iso ? new Date(iso).toLocaleString(undefined, { weekday: 'short', hour: '2-digit', minute: '2-digit', month: 'short', day: 'numeric' }) : '—';
}

export default function SteamPage() {
  const { league } = useFilters();
  const navigate = useNavigate();
  const [feed, setFeed] = useState(null);
  const [matches, setMatches] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    setError(null);
    Promise.all([
      fetchSteamFeed({ league }),
      fetchLiveMatches({ league }),
    ])
      .then(([f, m]) => { setFeed(f); setMatches(m); })
      .catch(e => setError(e.message));
  }, [league]);

  const totalMoves = feed ? feed.reduce((n, f) => n + f.move_count, 0) : 0;
  const sharpFixtures = feed ? feed.filter(f => f.pinnacle_move).length : 0;

  return (
    <div>
      <h1 className="page-title">Steam Feed</h1>
      <p className="page-subtitle">
        Fixtures with recent sharp line moves, captured live by the-odds-api poller.
        A steam move is a sudden shortening of a line (implied probability jumping &gt; 3%
        in one polling window). Sharp-book involvement ranks a fixture to the top.
      </p>

      {error && <div className="empty-state" style={{ color: '#ef4444' }}>Error: {error}</div>}

      {feed && (
        <div className="stat-grid">
          <div className="stat-card">
            <div className="stat-value">{feed.length}</div>
            <div className="stat-label">Fixtures with steam</div>
          </div>
          <div className="stat-card">
            <div className="stat-value" style={{ color: '#22c55e' }}>{sharpFixtures}</div>
            <div className="stat-label">With sharp move</div>
          </div>
          <div className="stat-card">
            <div className="stat-value">{totalMoves}</div>
            <div className="stat-label">Total moves</div>
          </div>
          <div className="stat-card">
            <div className="stat-value">{matches ? matches.length : '—'}</div>
            <div className="stat-label">Live fixtures</div>
          </div>
        </div>
      )}

      <div className="chart-card">
        <div className="chart-title">Ranked steam feed</div>
        {feed && feed.length === 0 && (
          <div className="empty-state">
            No steam moves detected yet. Run the poller during the 48h before kickoff,
            then <code>python -m backend.analytics.steam</code> to scan for moves.
          </div>
        )}
        {feed && feed.length > 0 && (
          <table>
            <thead>
              <tr>
                <th>Fixture</th><th>League</th><th>Kickoff</th>
                <th>Moves</th><th>Biggest Δ</th><th>Sharp?</th><th></th>
              </tr>
            </thead>
            <tbody>
              {feed.map(f => (
                <tr
                  key={f.match_id}
                  className="match-list-row"
                  onClick={() => navigate(`/match/${f.match_id}/drift`)}
                >
                  <td style={{ color: '#e2e8f0', fontWeight: 500 }}>
                    {f.home_team} vs {f.away_team}
                  </td>
                  <td>{f.league_code}</td>
                  <td>{fmtKO(f.kickoff_utc)}</td>
                  <td>{f.move_count}</td>
                  <td style={{ color: '#22c55e', fontWeight: 600 }}>
                    +{(f.max_delta_prob * 100).toFixed(1)}%
                  </td>
                  <td>{f.pinnacle_move ? <span className="steam-flag">SHARP</span> : ''}</td>
                  <td style={{ color: '#38bdf8' }}>View tape →</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      <div className="chart-card">
        <div className="chart-title">All live fixtures (with intraday snapshots)</div>
        {matches && matches.length === 0 && (
          <div className="empty-state">
            No live snapshots captured yet. Configure <code>ODDS_API_KEY</code> and run
            the poller, or wait for the scheduled GitHub Action.
          </div>
        )}
        {matches && matches.length > 0 && (
          <table>
            <thead>
              <tr><th>Fixture</th><th>League</th><th>Kickoff</th><th></th></tr>
            </thead>
            <tbody>
              {matches.map(m => (
                <tr
                  key={m.match_id}
                  className="match-list-row"
                  onClick={() => navigate(`/match/${m.match_id}/drift`)}
                >
                  <td style={{ color: '#e2e8f0', fontWeight: 500 }}>
                    {m.home_team} vs {m.away_team}
                  </td>
                  <td>{m.league_name}</td>
                  <td>{fmtKO(m.kickoff_utc)}</td>
                  <td style={{ color: '#38bdf8' }}>Drift Tape →</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      <p className="disclaimer">
        Live data depends on the-odds-api free tier (~500 requests/month), scoped to one
        league and polled only in the 48h before kickoff. If the quota is exhausted the live
        layer goes dark, but the historical dashboard is unaffected.
      </p>
    </div>
  );
}
