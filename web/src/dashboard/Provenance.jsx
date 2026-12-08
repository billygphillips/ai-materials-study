import { DOCS_URL, DOCS_PAGES_URL } from '../components/AppBar.jsx'
import { D } from './strings.js'
import { provenanceParts } from './view.js'

// The line under every results table and chart: what the numbers came from.
export default function Provenance({ provenance }) {
  const p = provenanceParts(provenance)
  return (
    <p className="prov">
      {p.data} · {p.sample} · <code>{p.studyId}</code> {p.version} · <code>{p.hash}</code> ·{' '}
      {D.provAids} <code>{p.aids}</code> ·{' '}
      <a href={`${DOCS_PAGES_URL}data-dictionary`}>{D.provAbout}</a>
    </p>
  )
}
