import { useEffect, useState } from 'react'
import { api } from '../api.js'
import { E } from '../explainStrings.js'
import { describeRecord, recordForStep } from '../session/explain.js'
import '../styles/explain.css'

// The explain panel (demo mode only; the page renders it only when the switch is on). It asks
// GET /api/session/explain for the current step each time the session moves on. The session
// token is sent in the Authorization header by the API client, never in the URL. Everything is
// shown as plain text.
export default function ExplainPanel({ studyId, revision, stepKind }) {
  // The answer is kept with the revision it was fetched for, so an old step's text is never
  // shown next to a new step.
  const [loaded, setLoaded] = useState(null) // { revision, data } or { revision, failed }

  useEffect(() => {
    const controller = new AbortController()
    api
      .getExplain(studyId, { signal: controller.signal })
      .then((data) => setLoaded({ revision, data }))
      .catch((error) => {
        if (error?.name !== 'AbortError') setLoaded({ revision, failed: true })
      })
    return () => controller.abort()
  }, [studyId, revision])

  const current = loaded?.revision === revision ? loaded : null
  const record = current?.data ? recordForStep(current.data.recorded, stepKind) : null

  return (
    <aside className="explain" id="explain" aria-label={E.panelLabel}>
      {!current && <p className="muted">{E.loading}</p>}
      {current?.failed && <p role="alert">{E.failed}</p>}
      {current?.data && (
        <>
          <h2>{E.purposeHeading}</h2>
          <p>{current.data.purpose}</p>
          <h2>{E.recordedHeading}</h2>
          <details>
            <summary>{E.recordedSummary}</summary>
            {record ? (
              <>
                <pre>{describeRecord(record)}</pre>
                <p className="small muted">{E.latestNote}</p>
              </>
            ) : (
              <p className="small">{E.noRecord}</p>
            )}
            <p className="small">{E.notShown}</p>
          </details>
          <p className="muted small">{E.demoOnly}</p>
        </>
      )}
    </aside>
  )
}
