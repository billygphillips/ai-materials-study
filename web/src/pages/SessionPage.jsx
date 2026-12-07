import { useEffect, useState } from 'react'
import { useParams, useSearchParams } from 'react-router'
import { api, ApiError } from '../api.js'
import ParticipantHeader from '../components/ParticipantHeader.jsx'

// "/s/:studyId": a participant session. This page owns the session lifecycle: resume from the
// stored token after a reload, or start a new session. The screens for each step come in
// later issues; here a step shows only its text.
//
// The study link may carry ?participant=...&experiment=...; those are ids, not secrets. The
// session token is never put in the URL.
export default function SessionPage() {
  const { studyId } = useParams()
  const [searchParams] = useSearchParams()
  const [phase, setPhase] = useState(api.hasToken(studyId) ? 'resuming' : 'ready')
  const [session, setSession] = useState(null) // { revision, state }
  const [error, setError] = useState('')
  const [participantId, setParticipantId] = useState(searchParams.get('participant') ?? '')
  const [starting, setStarting] = useState(false)
  const [explainOn, setExplainOn] = useState(false)

  // Resume after a reload (or when opened again in the same tab).
  useEffect(() => {
    if (phase !== 'resuming') return undefined
    const controller = new AbortController()
    api
      .getSession(studyId, { signal: controller.signal })
      .then((result) => {
        setSession(result)
        setPhase('active')
      })
      .catch((err) => {
        if (err.name === 'AbortError') return
        setError(err instanceof ApiError ? err.message : 'Something went wrong.')
        setPhase('ready')
      })
    return () => controller.abort()
  }, [phase, studyId])

  async function start(event) {
    event.preventDefault()
    setStarting(true)
    setError('')
    try {
      const result = await api.startSession(studyId, {
        participantId,
        experimentId: searchParams.get('experiment') ?? studyId,
        studyKey: searchParams.get('key') ?? undefined,
      })
      setSession(result)
      setPhase('active')
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Something went wrong.')
    } finally {
      setStarting(false)
    }
  }

  const state = session?.state
  return (
    <>
      <ParticipantHeader
        title={state?.title ?? 'Study'}
        mode={state?.mode}
        explainAllowed={state?.explain_mode === true}
        explainOn={explainOn}
        onExplainChange={setExplainOn}
      />
      <main id="main" className="pmain" aria-busy={phase === 'resuming'}>
        {phase === 'resuming' && <p className="muted">Loading…</p>}

        {phase === 'ready' && (
          <form onSubmit={start}>
            <h1>Before you begin</h1>
            <p>Enter the participant id from your study link, then press Begin.</p>
            <div className="pfield">
              <label htmlFor="participant">Participant id</label>
              <input
                id="participant"
                name="participant"
                autoComplete="off"
                value={participantId}
                onChange={(event) => setParticipantId(event.target.value)}
                aria-describedby={error ? 'start-error' : undefined}
              />
            </div>
            {error && (
              <p id="start-error" role="alert" className="error-text">
                {error}
              </p>
            )}
            <button className="pbtn" type="submit" disabled={starting || !participantId.trim()}>
              {starting ? 'Starting…' : 'Begin'}
            </button>
          </form>
        )}

        {phase === 'active' && state && (
          <>
            <h1>Step: {state.kind}</h1>
            {state.text && <p style={{ whiteSpace: 'pre-wrap' }}>{state.text}</p>}
            <p className="muted">The screen for this step is not built yet.</p>
          </>
        )}
      </main>
      {state?.mode === 'demo' && (
        <footer className="pfoot">
          Demo study. A personal project, not an official tool of any institution.
        </footer>
      )}
    </>
  )
}
