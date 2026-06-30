import { useFilters } from '../FilterContext';

export default function FilterBar() {
  const { leagues, seasons, league, setLeague, season, setSeason, method, setMethod } = useFilters();

  return (
    <div className="filter-bar-wrapper">
      <div className="filter-bar">
        <label>League</label>
        <select value={league} onChange={e => setLeague(e.target.value)}>
          <option value="">All leagues</option>
          {leagues.map(l => (
            <option key={l.code} value={l.code}>{l.name}</option>
          ))}
        </select>

        <label>Season</label>
        <select value={season} onChange={e => setSeason(e.target.value)}>
          <option value="">All seasons</option>
          {seasons.map(s => (
            <option key={s} value={s}>{s}</option>
          ))}
        </select>

        <div className="filter-divider" />

        <label>De-vig method</label>
        <div className="method-group">
          <button
            className={method === 'multiplicative' ? 'active' : ''}
            onClick={() => setMethod('multiplicative')}
          >
            Multiplicative
          </button>
          <button
            className={method === 'shin' ? 'active' : ''}
            onClick={() => setMethod('shin')}
          >
            Shin
          </button>
        </div>
      </div>
    </div>
  );
}
