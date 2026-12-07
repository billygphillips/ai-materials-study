import { Link, useParams } from 'react-router'

// "/studies/:id/...": the study dashboard. The sections (setup, design, data, results, power,
// export) are separate issues; this keeps the route and the breadcrumb in place.
export default function DashboardPage() {
  const { id, '*': section } = useParams()
  return (
    <main id="main" className="page">
      <nav className="breadcrumbs" aria-label="Breadcrumb">
        <Link to="/">Studies</Link> / <code>{id}</code>
        {section ? <> / {section}</> : null}
      </nav>
      <h1>
        Study <code>{id}</code>
      </h1>
      <div className="panel">
        <p className="muted">The study dashboard is not built yet.</p>
      </div>
    </main>
  )
}
