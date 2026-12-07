import { BrowserRouter, Route, Routes } from 'react-router'
import AppLayout from './components/AppLayout.jsx'
import ParticipantLayout from './components/ParticipantLayout.jsx'
import { InstanceProvider } from './instance.jsx'
import DashboardPage from './pages/DashboardPage.jsx'
import NotFoundPage from './pages/NotFoundPage.jsx'
import RootPage from './pages/RootPage.jsx'
import SessionPage from './pages/SessionPage.jsx'

// Routes:
//   /                  studies list (demo) or one neutral sentence (live)
//   /studies/:id/...   study dashboard
//   /s/:studyId        participant session (its own layout: no app bar)
export default function App() {
  return (
    <BrowserRouter>
      <InstanceProvider>
        <Routes>
          <Route element={<AppLayout />}>
            <Route path="/" element={<RootPage />} />
            <Route path="/studies/:id/*" element={<DashboardPage />} />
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
