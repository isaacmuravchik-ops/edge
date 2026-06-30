async function get(path, params = {}) {
  const clean = Object.fromEntries(
    Object.entries(params).filter(([, v]) => v !== '' && v != null)
  );
  const qs = new URLSearchParams(clean).toString();
  const res = await fetch(qs ? `${path}?${qs}` : path);
  if (!res.ok) throw new Error(`${res.status} ${res.statusText}`);
  return res.json();
}

export const fetchCalibration = (params) => get('/api/calibration', params);
export const fetchBias = (params) => get('/api/bias', params);
export const fetchMargins = (params) => get('/api/margins', params);
export const fetchDrift = (params) => get('/api/drift-summary', params);
