import { BrowserRouter, Routes, Route, NavLink } from 'react-router-dom';
import { FilterProvider } from './FilterContext';
import FilterBar from './components/FilterBar';
import CalibrationPage from './pages/CalibrationPage';
import BiasPage from './pages/BiasPage';
import MarginsPage from './pages/MarginsPage';
import DriftPage from './pages/DriftPage';
import ClvPage from './pages/ClvPage';
import SteamPage from './pages/SteamPage';
import MatchDriftPage from './pages/MatchDriftPage';

export default function App() {
  return (
    <FilterProvider>
      <BrowserRouter>
        <nav>
          <span className="brand">EDGE</span>
          <NavLink to="/calibration">Calibration</NavLink>
          <NavLink to="/bias">Bias Curve</NavLink>
          <NavLink to="/margins">Margins</NavLink>
          <NavLink to="/drift-summary">Drift</NavLink>
          <NavLink to="/clv">CLV / Backtest</NavLink>
          <NavLink to="/steam">Steam Feed</NavLink>
        </nav>
        <FilterBar />
        <main>
          <Routes>
            <Route path="/" element={<CalibrationPage />} />
            <Route path="/calibration" element={<CalibrationPage />} />
            <Route path="/bias" element={<BiasPage />} />
            <Route path="/margins" element={<MarginsPage />} />
            <Route path="/drift-summary" element={<DriftPage />} />
            <Route path="/clv" element={<ClvPage />} />
            <Route path="/steam" element={<SteamPage />} />
            <Route path="/match/:id/drift" element={<MatchDriftPage />} />
          </Routes>
        </main>
      </BrowserRouter>
    </FilterProvider>
  );
}
