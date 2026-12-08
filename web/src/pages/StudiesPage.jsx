import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import { api, ApiError } from '../api.js'
import { DOCS_URL, DOCS_PAGES_URL } from '../components/AppBar.jsx'
import Tag from '../components/Tag.jsx'
import { useInstance } from '../instance.jsx'
import { S } from '../strings.js'
import { armsText, conditionsText, designText, safeHttpUrl, sessionLines } from '../studiesView.js'

// The list of studies on this copy. Every value comes from the API and is shown as plain text
// (React escapes it; nothing here sets HTML).
//
// `onUnauthorized` is called when a live copy answers 401 (no or wrong researcher token).
export default function StudiesPage({ onUnauthorized }) {
  const { mode, version, dataPolicy, sourceUrl } = useInstance()
  const [studies, setStudies] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    const controller = new AbortController()
    api
      .studies({ signal: controller.signal })
      .then((body) => setStudies(body?.studies ?? []))
      .catch((err) => {
        if (err.name === 'AbortError') return
        if (err instanceof ApiError && err.status === 401 && onUnauthorized) {
          onUnauthorized()
          return
        }
        setError(S.studiesFailed)
      })
    return () => controller.abort()
  }, [onUnauthorized])

  const source = safeHttpUrl(sourceUrl)
  return (
    <div className="start-grid">
      <main id="main" className="start-main" aria-busy={studies === null && !error}>
        <h1>{S.studiesHeading}</h1>
        <p className="lead">{S.studiesLead}</p>
        {mode === 'demo' && (
          <div className="notice" role="note">
            <strong>{S.demoNoticeLead}</strong>
            {S.demoNoticeRest}
            <a href={`${DOCS_PAGES_URL}self-hosting`}>{S.demoNoticeLink}</a>.
          </div>
        )}

        {error && (
          <p role="alert" className="error-text">
            {error}
          </p>
        )}
        {!error && studies === null && <p className="muted">{S.loadingStudies}</p>}
        {studies !== null && studies.length === 0 && <p className="muted">{S.noStudies}</p>}
        {studies !== null && studies.length > 0 && (
          <table className="plain studies">
            <thead>
              <tr>
                <th scope="col" className="col-study">
                  {S.colStudy}
                </th>
                <th scope="col">{S.colDesign}</th>
                <th scope="col">{S.colConditions}</th>
                <th scope="col">{S.colStatus}</th>
                <th scope="col">{S.colSessions}</th>
                <th scope="col">
                  <span className="visually-hidden">{S.colActions}</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {studies.map((study) => (
                <StudyRow key={study.study_id} study={study} />
              ))}
            </tbody>
          </table>
        )}
        <p className="muted small add-study">
          {S.addStudyBefore}
          <code>config/</code>
          {S.addStudyMiddle}
          <code>cli validate</code>
          {S.addStudyAfter}
          <a href={`${DOCS_PAGES_URL}study-config`}>{S.addStudyLink}</a>.
        </p>
      </main>

      <aside className="start-side">
        <section className="sidebox" aria-labelledby="docs-heading">
          <h2 id="docs-heading">{S.docsHeading}</h2>
          <ul className="links-plain">
            <li>
              <a href={`${DOCS_PAGES_URL}overview`}>{S.docsOverview}</a>
            </li>
            <li>
              <a href={`${DOCS_PAGES_URL}quick-start`}>{S.docsQuickStart}</a>
            </li>
            <li>
              <a href={`${DOCS_PAGES_URL}demo-study`}>{S.docsDemo}</a>
            </li>
            <li>
              <a href={`${DOCS_PAGES_URL}study-dashboard`}>{S.docsDashboard}</a>
            </li>
            <li>
              <a href={DOCS_URL}>{S.docsAll}</a>
            </li>
          </ul>
        </section>
        <section className="sidebox" aria-labelledby="about-heading">
          <h2 id="about-heading">{S.aboutHeading}</h2>
          <table className="kv compact">
            <tbody>
              <tr>
                <th scope="row">{S.aboutVersion}</th>
                <td>{version ? <code>v{version}</code> : '-'}</td>
              </tr>
              <tr>
                <th scope="row">{S.aboutMode}</th>
                <td>{mode ? <code>{mode}</code> : '-'}</td>
              </tr>
              <tr>
                <th scope="row">{S.aboutData}</th>
                <td>{dataPolicy ?? S.aboutDataUnknown}</td>
              </tr>
              <tr>
                <th scope="row">{S.aboutSource}</th>
                <td>{source ? <a href={source}>{S.aboutSourceLink}</a> : '-'}</td>
              </tr>
            </tbody>
          </table>
        </section>
      </aside>
    </div>
  )
}

function StudyRow({ study }) {
  const id = study.study_id
  const lines = sessionLines(study.sessions)
  const demo = study.mode === 'demo'
  return (
    <tr>
      <td data-label={S.colStudy}>
        <Link to={`/studies/${encodeURIComponent(id)}`}>
          <code>{id}</code>
        </Link>
        <div className="q">{study.research_question}</div>
      </td>
      <td data-label={S.colDesign}>{designText(study.design)}</td>
      <td data-label={S.colConditions}>
        {conditionsText(study.conditions)}
        {study.arms?.length > 0 && (
          <div className="q">
            {S.armsLabel} {armsText(study.arms)}
          </div>
        )}
      </td>
      <td data-label={S.colStatus}>
        <Tag demo={demo}>{demo ? S.statusDemo : S.statusLive}</Tag>
      </td>
      <td data-label={S.colSessions} className="sessions">
        {lines.length === 0
          ? S.noSessions
          : lines.map((line) => (
              <span key={line} className="line">
                {line}
              </span>
            ))}
      </td>
      <td className="acts">
        <Link to={`/studies/${encodeURIComponent(id)}`} aria-label={S.openDashboardFor(id)}>
          {S.openDashboard}
        </Link>
        <Link to={`/s/${encodeURIComponent(id)}`} aria-label={S.previewFor(id)}>
          {S.previewAsParticipant}
        </Link>
      </td>
    </tr>
  )
}
