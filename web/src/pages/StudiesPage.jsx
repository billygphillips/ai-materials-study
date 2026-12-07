import { DOCS_URL } from '../components/AppBar.jsx'

// The list of studies on this copy. The table itself comes with the studies screen (a later
// issue); this is the page frame with its intro text.
export default function StudiesPage() {
  return (
    <main id="main" className="page">
      <h1>Studies</h1>
      <p className="lead">
        The studies on this copy of the template. Each one tests people or language models on tasks
        that have a correct answer, with or without an aid, and is defined by one config file.
      </p>
      <div className="notice" role="note">
        <strong>This is a demo copy.</strong> The studies here use invented material and simulated
        data. Real studies run on your own copy; see the <a href={DOCS_URL}>documentation</a> for
        how to set one up.
      </div>
      <div className="panel">
        <p className="muted">The table of studies is not built yet.</p>
      </div>
    </main>
  )
}
