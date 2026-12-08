import { useCallback } from 'react'
import { useOutletContext } from 'react-router'
import { api } from '../api.js'
import { ArmsTable, ComparisonsList } from './ArmsTables.jsx'
import { TourBox, useTargetClass } from './TourContext.jsx'
import { D } from './strings.js'
import useStudyFetch from './useStudyFetch.js'

// Setup: the study's config in readable form and the result of the study checks. Everything
// comes from GET /api/studies/:id/setup and is shown as plain text.
export default function SetupPage() {
  const { id, onUnauthorized } = useOutletContext()
  const load = useCallback((options) => api.studySetup(id, options), [id])
  const { status, data } = useStudyFetch(load, onUnauthorized)
  const validationClass = useTargetClass('tour-validation')

  return (
    <>
      <h1>{D.setupHeading}</h1>
      <p className="lead">{D.setupLead}</p>
      {status === 'loading' && <p className="muted">{D.loadingStudy}</p>}
      {status === 'error' && (
        <p role="alert" className="error-text">
          {D.setupFailed}
        </p>
      )}
      {data && (
        <>
          <TourBox target="tour-validation" />
          <section className={`box ${validationClass}`} aria-labelledby="setup-validation">
            <h2 id="setup-validation">{D.validationHeading}</h2>
            <p className="muted small">{D.validationLead}</p>
            <p className={data.validation.ok ? '' : 'error-text'} role="status">
              {data.validation.ok ? D.validationOk : D.validationBad}
            </p>
            {data.validation.errors.length > 0 && (
              <ul>
                {data.validation.errors.map((e) => (
                  <li key={e}>{e}</li>
                ))}
              </ul>
            )}
            {data.validation.warnings.length > 0 && (
              <>
                <h3>{D.validationWarnings}</h3>
                <ul>
                  {data.validation.warnings.map((w) => (
                    <li key={w}>{w}</li>
                  ))}
                </ul>
              </>
            )}
          </section>

          <section className="box" aria-labelledby="setup-config">
            <h2 id="setup-config">{D.configHeading}</h2>
            <table className="kv wide">
              <tbody>
                <Row label={D.rowStudy}>
                  <code>{data.study_id}</code> {data.title}
                </Row>
                <Row label={D.rowVersion}>{data.version}</Row>
                <Row label={D.rowHash}>
                  <code className="hash-full">{data.config_hash}</code>
                </Row>
                <Row label={D.rowMode}>{D.modeWords[data.mode]}</Row>
                <Row label={D.rowDesign}>{D.designWords[data.design]}</Row>
                <Row label={D.rowConditions}>
                  {data.arms.length > 0
                    ? D.armsSummary(data.arms.length)
                    : data.conditions
                        .map((c) => `${c.label} (${c.aid_source})`)
                        .join(D.conditionsJoin)}
                </Row>
                <Row label={D.rowAid}>
                  {D.aidLine(data.aid_label, data.aid_display, data.aid_selection)}
                </Row>
                <Row label={D.rowMaterials}>
                  {data.materials_fake ? D.materialsFake : D.materialsReal}
                </Row>
                <Row label={D.rowCaps}>
                  {D.capsLine(data.caps.max_sessions, data.caps.starts_per_ip_per_hour)}
                  {data.caps.allowlist ? `; ${D.allowlistOn}` : ''}
                </Row>
                <Row label={D.rowPlanned}>{data.planned_n}</Row>
                <Row label={D.rowExclusions}>
                  {data.exclusions.length ? <code>{data.exclusions.join(', ')}</code> : D.none}
                </Row>
                <Row label={D.rowChecks}>{data.checks.join('; ')}</Row>
                <Row label={D.rowAnalysis}>
                  <code>{D.analysisLine(data.primary_analysis, data.secondary_analyses)}</code>
                </Row>
              </tbody>
            </table>
          </section>

          {data.arms.length > 0 && (
            <section className="box" aria-labelledby="setup-arms">
              <ArmsTable arms={data.arms} headingId="setup-arms" />
              <ComparisonsList comparisons={data.comparisons} />
            </section>
          )}

          <section className="box" aria-labelledby="setup-items">
            <h2 id="setup-items">{D.itemsHeading}</h2>
            <p className="muted small">{D.itemsLead}</p>
            <div className="table-scroll">
              <table className="plain">
                <thead>
                  <tr>
                    <th scope="col">{D.colTask}</th>
                    <th scope="col" className="num">
                      {D.colScored}
                    </th>
                    <th scope="col" className="num">
                      {D.colPractice}
                    </th>
                    <th scope="col" className="num">
                      {D.colAttention}
                    </th>
                    <th scope="col" className="num">
                      {D.colAids}
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {data.task_types.map((t) => (
                    <tr key={t.task_type}>
                      <th scope="row">
                        <code>{t.task_type}</code>
                      </th>
                      <td className="num">{t.scored_items}</td>
                      <td className="num">{t.practice_items}</td>
                      <td className="num">{t.attention_items}</td>
                      <td className="num">{t.aids}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          <section className="box" aria-labelledby="setup-flow">
            <h2 id="setup-flow">{D.flowHeading}</h2>
            <p className="muted small">{D.flowLead}</p>
            <div className="table-scroll">
              <table className="plain">
                <thead>
                  <tr>
                    <th scope="col">{D.colStep}</th>
                    <th scope="col">{D.colDetail}</th>
                  </tr>
                </thead>
                <tbody>
                  {data.flow.map((step, i) => (
                    <tr key={i}>
                      <th scope="row">
                        <code>{step.kind}</code>
                      </th>
                      <td>{step.detail}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </>
      )}
    </>
  )
}

function Row({ label, children }) {
  return (
    <tr>
      <th scope="row">{label}</th>
      <td>{children}</td>
    </tr>
  )
}
