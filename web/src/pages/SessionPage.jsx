import { useEffect, useRef, useState } from 'react'
import { useParams } from 'react-router'
import { api, ApiError } from '../api.js'
import ExplainPanel from '../components/ExplainPanel.jsx'
import ParticipantHeader from '../components/ParticipantHeader.jsx'
import { useInstance } from '../instance.jsx'
import { explainAvailable } from '../session/explain.js'
import { DEFAULT_ENTRY, readLink } from '../session/link.js'
import { choosePayload } from '../session/payloads.js'
import PracticeFeedback from '../screens/PracticeFeedback.jsx'
import StepScreen from '../screens/StepScreen.jsx'
import { S } from '../strings.js'

// "/s/:studyId": a participant session. This page owns the session lifecycle: resume from the
// stored token after a reload, or start a new session, then show the screen for whatever step
// the server says the session is on. The server decides what comes next; this page only
// reports what the participant did and shows the state it gets back.
//
// The study link carries the ids in its query string, under the parameter names the study's
// config gives (default participant_id, experiment_id, study_key); the page asks the API for
// the names. Ids are not secrets. The session token is never put in the URL. A live study
// whose link has no participant id shows a plain message instead of a form; a demo copy keeps
// the form, so a visitor who arrives from the studies list can type any id.
export default function SessionPage() {
  const { studyId } = useParams()
  const instance = useInstance()
  const [phase, setPhase] = useState(api.hasToken(studyId) ? 'resuming' : 'ready')
  const [session, setSession] = useState(null) // { revision, state }
  const [error, setError] = useState('')
  const [typedId, setTypedId] = useState('') // demo copies only, when the link has no id
  const [entry, setEntry] = useState(null) // the link's parameter names, from the API
  const [starting, setStarting] = useState(false)
  const [explainOn, setExplainOn] = useState(false)
  const [sending, setSending] = useState(false)
  const [sendError, setSendError] = useState('')
  const [notice, setNotice] = useState('')
  // The revision whose practice feedback the participant has read (local only).
  const [feedbackSeen, setFeedbackSeen] = useState(-1)
  const pending = useRef(null) // the last submit attempt, kept so a retry repeats it exactly
  const lastLog = useRef(null) // the previous step's logged event kinds (for explain mode)
  const lastItem = useRef(null) // the previous puzzle's options, to word the practice feedback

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
        setError(err instanceof ApiError ? err.message : S.resumeFailed)
        setPhase('ready')
      })
    return () => controller.abort()
  }, [phase, studyId])

  // The link's parameter names (before starting). If the API cannot say, use the defaults and
  // let the start itself report any problem.
  useEffect(() => {
    if (phase !== 'ready' || entry) return undefined
    const controller = new AbortController()
    api
      .entry(studyId, { signal: controller.signal })
      .then((result) => setEntry(result?.participant_param ? result : DEFAULT_ENTRY))
      .catch((err) => {
        if (err.name !== 'AbortError') setEntry(DEFAULT_ENTRY)
      })
    return () => controller.abort()
  }, [phase, entry, studyId])

  const link = entry ? readLink(window.location.search, entry, studyId) : null
  const demoCopy = instance.mode === 'demo'
  const participantId = link?.participantId || (demoCopy ? typedId.trim() : '')
  const waitingForLink = phase === 'ready' && (!link || instance.status === 'loading')
  const missingId = phase === 'ready' && !waitingForLink && !participantId && !demoCopy

  async function start(event) {
    event.preventDefault()
    setStarting(true)
    setError('')
    try {
      const result = await api.startSession(studyId, {
        participantId,
        experimentId: link.experimentId,
        studyKey: link.studyKey || undefined,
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

  // Reports the participant's answer for the current step.
  //   fingerprint: a string for what they chose or typed (not the browser events)
  //   makePayload: builds the payload when this is not a repeat of a failed attempt
  async function send(fingerprint, makePayload) {
    if (sending || !session) return
    const revision = session.revision
    const payload = choosePayload(pending.current, revision, fingerprint, makePayload)
    pending.current = { revision, fingerprint, payload }
    setSending(true)
    setSendError('')
    setNotice('')
    try {
      const result = await api.advance(studyId, revision, payload)
      pending.current = null
      lastItem.current = state.item ?? null
      lastLog.current = state.log_events ?? null
      setSession(result)
    } catch (err) {
      if (!(err instanceof ApiError)) {
        setSendError(S.sendFailed)
      } else if (err.status === 401) {
        setError(err.message)
        setSession(null)
        setPhase('ready')
      } else if (err.status === 409) {
        // Stale (another tab, a double submit) or the session is closed: load what the server
        // has and show that.
        pending.current = null
        await reload()
        setNotice(S.refreshed)
      } else if (err.network || err.status >= 500) {
        setSendError(S.sendFailed)
      } else {
        setSendError(S.notAccepted(err.message))
      }
    } finally {
      setSending(false)
    }
  }

  async function reload() {
    try {
      setSession(await api.getSession(studyId))
    } catch (err) {
      setSendError(err instanceof ApiError ? err.message : S.resumeFailed)
    }
  }

  // After each new screen: tell screen readers and move keyboard focus to the heading, and put
  // the study title in the tab title.
  const revision = state?.revision
  const kind = state?.kind
  useEffect(() => {
    if (revision === undefined) return
    window.scrollTo(0, 0)
    document.getElementById('step-heading')?.focus({ preventScroll: true })
  }, [revision, kind, feedbackSeen])
  useEffect(() => {
    document.title = state?.title ? state.title : 'Study'
  }, [state?.title])

  // Never in live mode, whatever else the state says; the panel (and its request) exist only
  // while the switch is on.
  const explainAllowed = explainAvailable(state)
  const explainShown = explainAllowed && explainOn
  const showFeedback = state?.practice_feedback && feedbackSeen !== state.revision
  return (
    <>
      <ParticipantHeader
        title={state?.title ?? 'Study'}
        mode={state?.mode}
        explainAllowed={explainAllowed}
        explainOn={explainOn}
        onExplainChange={setExplainOn}
      />
      <div className={explainShown ? 'playout with-explain' : 'playout'}>
        <main
          id="main"
          className="pmain"
          aria-busy={phase === 'resuming'}
          data-revision={state?.revision}
          data-step={showFeedback ? 'practice_feedback' : (state?.kind ?? phase)}
        >
          {phase === 'resuming' && <p className="muted">{S.loading}</p>}

          {waitingForLink && <p className="muted">{S.loading}</p>}

          {missingId && (
            <div className="pform">
              <h1 id="step-heading" tabIndex={-1} className="pheading">
                {S.missingIdHeading}
              </h1>
              <p>{S.missingIdBody}</p>
            </div>
          )}

          {phase === 'ready' && !waitingForLink && !missingId && (
            <form onSubmit={start}>
              <h1>{S.beforeBegin}</h1>
              {link.participantId ? (
                <p>{S.linkBeginHelp(link.participantId)}</p>
              ) : (
                <>
                  <p>{S.beginHelp}</p>
                  <div className="pfield">
                    <label htmlFor="participant">{S.participantId}</label>
                    <input
                      id="participant"
                      name="participant"
                      autoComplete="off"
                      value={typedId}
                      onChange={(event) => setTypedId(event.target.value)}
                      aria-describedby={error ? 'start-error' : undefined}
                    />
                  </div>
                </>
              )}
              {error && (
                <p id="start-error" role="alert" className="error-text">
                  {error}
                </p>
              )}
              <button className="pbtn" type="submit" disabled={starting || !participantId}>
                {starting ? S.starting : S.begin}
              </button>
            </form>
          )}

          {phase === 'active' && state && (
            <>
              {notice && (
                <p className="notice" role="status">
                  {notice}
                </p>
              )}
              {showFeedback ? (
                <PracticeFeedback
                  feedback={state.practice_feedback}
                  options={lastItem.current?.options}
                  onContinue={() => {
                    setNotice('')
                    setFeedbackSeen(state.revision)
                  }}
                />
              ) : (
                <StepScreen
                  key={state.revision}
                  state={state}
                  submit={{ sending, error: sendError, send }}
                  completion={session.completion}
                />
              )}
            </>
          )}
        </main>
        {explainShown && (
          <ExplainPanel
            studyId={studyId}
            revision={state.revision}
            screenKind={showFeedback ? 'practice_feedback' : state.kind}
            logEvents={showFeedback ? lastLog.current : state.log_events}
            scratchRecord={state.scratch_pad?.record === true}
          />
        )}
      </div>
      {state?.mode === 'demo' && (
        <footer className="pfoot">
          Demo study. A personal project, not an official tool of any institution.
        </footer>
      )}
    </>
  )
}
