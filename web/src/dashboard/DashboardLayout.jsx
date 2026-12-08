import { useCallback, useEffect, useMemo, useReducer, useRef, useState } from 'react'
import {
  Link,
  NavLink,
  Outlet,
  useLocation,
  useNavigate,
  useParams,
  useSearchParams,
} from 'react-router'
import { api, ApiError } from '../api.js'
import TokenPrompt from '../components/TokenPrompt.jsx'
import { useInstance } from '../instance.jsx'
import { sessionStore } from '../storage.js'
import { S } from '../strings.js'
import { TourBox, TourContext, useTargetClass } from './TourContext.jsx'
import { D } from './strings.js'
import { CLOSED, TOUR_STEPS, actionForKey, canAdvance, stepFromQuery, tourReducer } from './tour.js'

const SECTIONS = ['setup', 'design', 'data', 'results', 'power', 'export']
const TOUR_SEEN_KEY = 'studyrig.tour.seen'

// Remembers (per browser tab) that the tour has run, so it opens by itself only once.
const seen = {
  get() {
    try {
      return sessionStore()?.getItem(TOUR_SEEN_KEY) === '1'
    } catch {
      return false
    }
  },
  set() {
    try {
      sessionStore()?.setItem(TOUR_SEEN_KEY, '1')
    } catch {
      // A blocked store only means the tour may open again.
    }
  },
}

// "/studies/:id/...": the study dashboard frame. It holds what the pages share: the study's
// design (one request), the simulation result (so it survives a trip to another section) and
// the guided tour (which moves between Design and Results).
export default function DashboardLayout() {
  const { id } = useParams()
  const { status, mode } = useInstance()
  const [authed, setAuthed] = useState(api.hasResearcherToken())
  const [notice, setNotice] = useState('')
  const onUnauthorized = useCallback(() => {
    api.forgetResearcherToken()
    setAuthed(false)
    setNotice(S.tokenExpired)
  }, [])

  // Anything but a demo copy needs the researcher token (an unknown mode counts as live).
  if (status === 'loading') {
    return (
      <main id="main" className="page" aria-busy="true">
        <p className="muted">{S.loading}</p>
      </main>
    )
  }
  if (mode !== 'demo' && !authed) {
    return (
      <main id="main" className="page page-narrow">
        <p>{D.liveGate}</p>
        {mode === 'live' && <TokenPrompt notice={notice} onAccepted={() => setAuthed(true)} />}
      </main>
    )
  }
  return <Dashboard key={id} id={id} onUnauthorized={onUnauthorized} />
}

function Dashboard({ id, onUnauthorized }) {
  const location = useLocation()
  const navigate = useNavigate()
  const [params, setParams] = useSearchParams()
  const section = location.pathname.split('/')[3] ?? 'setup'

  // The design (cells, balance, summary): loaded once for every section of this study.
  const [design, setDesign] = useState({ status: 'loading', data: null })
  useEffect(() => {
    const controller = new AbortController()
    api
      .studyDesign(id, { signal: controller.signal })
      .then((data) => setDesign({ status: 'ready', data }))
      .catch((error) => {
        if (error.name === 'AbortError') return
        if (error instanceof ApiError && error.status === 401) onUnauthorized()
        else if (error instanceof ApiError && error.status === 404) setDesign({ status: 'missing' })
        else setDesign({ status: 'error' })
      })
    return () => controller.abort()
  }, [id, onUnauthorized])

  // The simulation: { status: 'idle' | 'running' | 'done' | 'error', data, error }.
  const [sim, setSim] = useState({ status: 'idle', data: null, error: '' })
  const generated = sim.status === 'done'

  // The tour.
  const [tour, dispatch] = useReducer(tourReducer, CLOSED)
  const opener = useRef(null) // what had focus when the tour was opened by hand
  const moving = useRef(null) // the section the tour itself is moving to

  const start = useCallback(
    (at = 0, from = null) => {
      opener.current = from
      dispatch({ type: 'start', at })
      moving.current = TOUR_STEPS[Math.min(Math.max(at, 0), TOUR_STEPS.length - 1)].page
      navigate(`/studies/${encodeURIComponent(id)}/${moving.current}`)
    },
    [id, navigate],
  )
  const end = useCallback(() => {
    seen.set()
    dispatch({ type: 'end' })
    moving.current = null
    const node = opener.current
    opener.current = null
    // Back to where the visitor was, after the box has left the page.
    setTimeout(
      () => (node && node.isConnected ? node : document.getElementById('main'))?.focus(),
      0,
    )
  }, [])
  const go = useCallback(
    (type) => {
      if (type === 'end') return end()
      if (type === 'next' && tour.step === TOUR_STEPS.length - 1) return end()
      const to = type === 'next' ? tour.step + 1 : tour.step - 1
      dispatch({ type })
      const page = TOUR_STEPS[to]?.page
      if (page && page !== section) {
        moving.current = page
        navigate(`/studies/${encodeURIComponent(id)}/${page}`)
      }
    },
    [end, id, navigate, section, tour.step],
  )

  // Arrow keys and Escape (see actionForKey for when they are left to a form control).
  useEffect(() => {
    if (tour.step === null) return undefined
    const onKey = (event) => {
      const action = actionForKey(
        {
          key: event.key,
          altKey: event.altKey,
          ctrlKey: event.ctrlKey,
          metaKey: event.metaKey,
          shiftKey: event.shiftKey,
          targetTag: event.target?.tagName,
          targetEditable: event.target?.isContentEditable,
        },
        { step: tour.step, generated },
      )
      if (action) {
        event.preventDefault()
        go(action)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [tour.step, generated, go])

  // Leaving the tour's page by hand (the sidebar, the back button) ends the tour. While the tour
  // is itself moving to another section, wait for it to arrive.
  useEffect(() => {
    if (tour.step === null) return
    if (moving.current !== null) {
      if (moving.current === section) moving.current = null
      return
    }
    if (TOUR_STEPS[tour.step].page !== section) {
      dispatch({ type: 'end' })
      seen.set()
    }
  }, [section, tour.step])

  // "?tour=4" starts at step 4; otherwise the tour opens once, on the first visit to Design or
  // Results in this browser tab.
  useEffect(() => {
    if (design.status !== 'ready') return
    const wanted = stepFromQuery(params.get('tour'))
    if (wanted !== null) {
      params.delete('tour')
      setParams(params, { replace: true })
      // A link counts as the tour's one automatic opening. Without this, arriving on the
      // tour's own section (a step on Results, say) looked like a first visit and restarted
      // the tour at that section's first step.
      seen.set()
      start(wanted)
    } else if (
      tour.step === null &&
      (section === 'design' || section === 'results') &&
      !seen.get()
    ) {
      seen.set()
      opener.current = null
      dispatch({ type: 'start', at: TOUR_STEPS.findIndex((s) => s.page === section) })
      moving.current = section
    }
    // `tour.step === null`: never restart a tour that is already open, whatever storage says.
    // Runs when the design has loaded or the section changes, not on every render.
  }, [design.status, section])

  const tourValue = useMemo(
    () => ({
      step: tour.step,
      generated,
      next: () => go('next'),
      back: () => go('back'),
      end,
      canNext: canAdvance(tour.step, generated),
    }),
    [tour.step, generated, go, end],
  )

  const studyName = <code>{id}</code>
  const sectionLabel = D.sections[section] ?? D.sections.setup
  return (
    <TourContext.Provider value={tourValue}>
      <div className="ws-layout">
        <Sidebar id={id} design={design.data} onTour={(from) => start(0, from)} />
        <main id="main" className="page" tabIndex={-1}>
          <nav className="breadcrumbs" aria-label={D.breadcrumbLabel}>
            <Link to="/">{D.breadcrumbStudies}</Link> /{' '}
            <Link to={`/studies/${encodeURIComponent(id)}`}>{studyName}</Link> / {sectionLabel}
          </nav>
          <TourBox target="tour-sidebar" />
          {design.status === 'loading' && <p className="muted">{D.loadingStudy}</p>}
          {design.status === 'missing' && (
            <>
              <h1>{D.studyNotFound}</h1>
              <p>
                <Link to="/">{D.backToStudies}</Link>
              </p>
            </>
          )}
          {design.status === 'error' && (
            <p role="alert" className="error-text">
              {D.designFailed}
            </p>
          )}
          {design.status === 'ready' && (
            <Outlet context={{ id, design: design.data, sim, setSim, onUnauthorized }} />
          )}
        </main>
      </div>
    </TourContext.Provider>
  )
}

function Sidebar({ id, design, onTour }) {
  const target = useTargetClass('tour-sidebar')
  const base = `/studies/${encodeURIComponent(id)}`
  return (
    <aside className={`sidebar ${target}`} aria-label={D.sidebarLabel}>
      <div className="sb-study">
        <span className="muted label">{D.studyLabel}</span>
        <code className="sb-id">{id}</code>
        {design && (
          <span className="muted label">
            v{design.version} · {D.designWords[design.design]} ·{' '}
            <code className="hash">{design.config_hash.slice(0, 6)}</code>
          </span>
        )}
      </div>
      <ul className="sb-nav">
        {SECTIONS.map((key) => (
          <li key={key}>
            <NavLink to={`${base}/${key}`} end>
              {D.sections[key]}
            </NavLink>
          </li>
        ))}
      </ul>
      <div className="sb-foot">
        <button type="button" className="linklike" onClick={(e) => onTour(e.currentTarget)}>
          {D.tourRestart}
        </button>
      </div>
    </aside>
  )
}
