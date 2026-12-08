import { useEffect, useState } from 'react'
import { api } from '../api.js'
import { E } from '../explainStrings.js'
import {
  decisionsFor,
  describeRecord,
  emptyText,
  notShownText,
  panelRecords,
} from '../session/explain.js'
import '../styles/explain.css'

// The explain panel (demo mode only; the page renders it only when the switch is on). It asks
// GET /api/session/explain each time the session moves on. The session token is sent in the
// Authorization header by the API client, never in the URL. Everything is shown as plain text.
//
// `screenKind` is the screen actually shown: the step kind, or "practice_feedback" while the
// local practice-feedback screen is up (the server is already on the next step then).
export default function ExplainPanel({
  studyId,
  revision,
  screenKind,
  logEvents = [],
  scratchRecord = false,
}) {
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
  const { current: own, earlier } = current?.data
    ? panelRecords(current.data.recorded, screenKind)
    : { current: null, earlier: null }
  const decisions = current?.data ? decisionsFor(current.data, screenKind) : []
  const armsHidden = current?.data?.arms_hidden === true
  const purpose =
    screenKind === 'practice_feedback' ? E.practiceFeedbackPurpose : current?.data?.purpose

  return (
    <aside className="explain" id="explain" aria-label={E.panelLabel}>
      {!current && <p className="muted">{E.loading}</p>}
      {current?.failed && <p role="alert">{E.failed}</p>}
      {current?.data && (
        <>
          <h2>{E.purposeHeading}</h2>
          <p>{purpose}</p>
          {decisions.length > 0 && (
            <>
              <h2>{E.decisionsHeading}</h2>
              <ul className="decisions">
                {decisions.map((text) => (
                  <li key={text}>{text}</li>
                ))}
              </ul>
            </>
          )}
          <h2>{E.recordedHeading}</h2>
          {/* A new key per screen closes the box again on every new step. */}
          <details key={`${revision}-${screenKind}`}>
            <summary>{E.recordedSummary}</summary>
            {own ? (
              <pre>{describeRecord(own, { armsHidden })}</pre>
            ) : (
              <p className="small">{emptyText(screenKind, scratchRecord)}</p>
            )}
            <p className="small">{notShownText(logEvents, screenKind)}</p>
            {armsHidden && (
              <p className="small" data-testid="arms-hidden-note">
                {E.armsHidden}
              </p>
            )}
          </details>
          {earlier && (
            <>
              <h2>{E.earlierHeading}</h2>
              <details key={`earlier-${revision}-${screenKind}`}>
                <summary>{E.recordedSummary}</summary>
                <pre>{describeRecord(earlier, { armsHidden })}</pre>
                <p className="small muted">{E.earlierNote}</p>
              </details>
            </>
          )}
          <p className="muted small">{E.demoOnly}</p>
        </>
      )}
    </aside>
  )
}
