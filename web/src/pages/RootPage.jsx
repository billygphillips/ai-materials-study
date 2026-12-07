import { useInstance } from '../instance.jsx'
import StudiesPage from './StudiesPage.jsx'

// "/": decided by the API. A demo copy opens on the list of studies. A live copy, or a copy
// whose mode we could not learn, shows one neutral sentence to anyone without a study link.
export default function RootPage() {
  const { status, mode } = useInstance()

  if (status === 'loading') {
    return (
      <main id="main" className="page" aria-busy="true">
        <p className="muted">Loading…</p>
      </main>
    )
  }
  if (mode === 'demo') return <StudiesPage />
  return (
    <main id="main" className="page page-narrow">
      <p>
        This server hosts research studies. If you are taking part in one, please open the link you
        were given.
      </p>
    </main>
  )
}
