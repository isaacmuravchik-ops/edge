import { createContext, useContext, useEffect, useState } from 'react';

const FilterCtx = createContext(null);

export function FilterProvider({ children }) {
  const [leagues, setLeagues] = useState([]);
  const [seasons, setSeasons] = useState([]);
  const [league, setLeague] = useState('');
  const [season, setSeason] = useState('');
  const [method, setMethod] = useState('multiplicative');

  useEffect(() => {
    fetch('/api/leagues').then(r => r.json()).then(setLeagues).catch(() => {});
    fetch('/api/seasons').then(r => r.json()).then(setSeasons).catch(() => {});
  }, []);

  return (
    <FilterCtx.Provider value={{ leagues, seasons, league, setLeague, season, setSeason, method, setMethod }}>
      {children}
    </FilterCtx.Provider>
  );
}

export const useFilters = () => useContext(FilterCtx);
