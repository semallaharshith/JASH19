import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { HealthProvider } from './components/ui';
import Layout from './components/Layout';
import Landing from './pages/Landing';
import Dashboard from './pages/Dashboard';
import Processing from './pages/Processing';
import Review from './pages/Review';
import Comparison from './pages/Comparison';
import Report from './pages/Report';
import History from './pages/History';
import Settings from './pages/Settings';
import Evaluation from './pages/Evaluation';

export default function App() {
  return (
    <HealthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/" element={<Landing />} />
          <Route element={<Layout />}>
            <Route path="/dashboard" element={<Dashboard />} />
            <Route path="/processing/:id" element={<Processing />} />
            <Route path="/review/:id" element={<Review />} />
            <Route path="/comparison" element={<Comparison />} />
            <Route path="/comparison/:id" element={<Comparison />} />
            <Route path="/report/:id" element={<Report />} />
            <Route path="/evaluation" element={<Evaluation />} />
            <Route path="/history" element={<History />} />
            <Route path="/settings" element={<Settings />} />
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
    </HealthProvider>
  );
}
