import { BrowserRouter, Navigate, Route, Routes } from 'react-router'
import AppLayout from './components/AppLayout.jsx'
import ParticipantLayout from './components/ParticipantLayout.jsx'
import { InstanceProvider } from './instance.jsx'
import DashboardLayout from './dashboard/DashboardLayout.jsx'
import DataPage from './dashboard/DataPage.jsx'
import DesignPage from './dashboard/DesignPage.jsx'
import PowerPage from './dashboard/PowerPage.jsx'
import { DashboardNotFound } from './dashboard/PlainSection.jsx'
import ExportPage from './dashboard/ExportPage.jsx'
import ResultsPage from './dashboard/ResultsPage.jsx'
import SetupPage from './dashboard/SetupPage.jsx'
import NotFoundPage from './pages/NotFoundPage.jsx'
import RootPage from './pages/RootPage.jsx'
import SessionPage from './pages/SessionPage.jsx'

// Routes:
//   /                  studies list (demo) or one neutral sentence (live)
//   /studies/:id/...   study dashboard (setup, design, data, results, power, export)
//   /s/:studyId        participant session (its own layout: no app bar)
export default function App() {
  return (
    <BrowserRouter>
      <InstanceProvider>
        <Routes>
          <Route element={<AppLayout />}>
            <Route path="/" element={<RootPage />} />
            <Route path="/studies/:id" element={<DashboardLayout />}>
              <Route index element={<Navigate to="setup" replace />} />
              <Route path="setup" element={<SetupPage />} />
              <Route path="design" element={<DesignPage />} />
              <Route path="data" element={<DataPage />} />
              <Route path="results" element={<ResultsPage />} />
              <Route path="power" element={<PowerPage />} />
              <Route path="export" element={<ExportPage />} />
              <Route path="*" element={<DashboardNotFound />} />
            </Route>
            <Route path="*" element={<NotFoundPage />} />
          </Route>
          <Route element={<ParticipantLayout />}>
            <Route path="/s/:studyId" element={<SessionPage />} />
          </Route>
        </Routes>
      </InstanceProvider>
    </BrowserRouter>
  )
}
