import { BrowserRouter, Routes, Route, NavLink } from 'react-router-dom';
import { FilterProvider } from './FilterContext';
import FilterBar from './components/FilterBar';
import CalibrationPage from './pages/CalibrationPage';
import BiasPage from './pages/BiasPage';
import MarginsPage from './pages/MarginsPage';
import DriftPage from './pages/DriftPage';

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
        </nav>
        <FilterBar />
        <main>
          <Routes>
            <Route path="/" element={<CalibrationPage />} />
            <Route path="/calibration" element={<CalibrationPage />} />
            <Route path="/bias" element={<BiasPage />} />
            <Route path="/margins" element={<MarginsPage />} />
            <Route path="/drift-summary" element={<DriftPage />} />
          </Routes>
        </main>
      </BrowserRouter>
    </FilterProvider>
  );
}
