async function get(path, params = {}) {
  const clean = Object.fromEntries(
    Object.entries(params).filter(([, v]) => v !== '' && v != null)
  );
  const qs = new URLSearchParams(clean).toString();
  const res = await fetch(qs ? `${path}?${qs}` : path);
  if (!res.ok) throw new Error(`${res.status} ${res.statusText}`);
  return res.json();
}

async function post(path, body) {
  const res = await fetch(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    let detail = `${res.status} ${res.statusText}`;
    try { detail = (await res.json()).detail || detail; } catch { /* ignore */ }
    throw new Error(detail);
  }
  return res.json();
}

export const fetchCalibration = (params) => get('/api/calibration', params);
export const fetchBias = (params) => get('/api/bias', params);
export const fetchMargins = (params) => get('/api/margins', params);
export const fetchDrift = (params) => get('/api/drift-summary', params);
export const runBacktest = (rule) => post('/api/backtest', rule);

// Phase 4 — live drift-capture layer
export const fetchLiveMatches = (params) => get('/api/live-matches', params);
export const fetchMatchDrift = (matchId) => get(`/api/match/${matchId}/drift`);
export const fetchSteamFeed = (params) => get('/api/steam-feed', params);
