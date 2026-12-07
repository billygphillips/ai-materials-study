import { BrowserRouter, Route, Routes } from 'react-router'
import AppLayout from './components/AppLayout.jsx'
import ParticipantLayout from './components/ParticipantLayout.jsx'
import { InstanceProvider } from './instance.jsx'
import DashboardLayout from './dashboard/DashboardLayout.jsx'
import DesignPage from './dashboard/DesignPage.jsx'
import PlainSection, { DashboardNotFound } from './dashboard/PlainSection.jsx'
import ResultsPage from './dashboard/ResultsPage.jsx'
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
              <Route index element={<PlainSection section="setup" />} />
              <Route path="design" element={<DesignPage />} />
              <Route path="data" element={<PlainSection section="data" />} />
              <Route path="results" element={<ResultsPage />} />
              <Route path="power" element={<PlainSection section="power" />} />
              <Route path="export" element={<PlainSection section="export" />} />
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
