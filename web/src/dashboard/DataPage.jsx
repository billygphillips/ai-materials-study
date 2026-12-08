import { useCallback } from 'react'
import { useOutletContext } from 'react-router'
import { api } from '../api.js'
import Tag from '../components/Tag.jsx'
import { ArmsTable, ComparisonsList } from './ArmsTables.jsx'
import { TourBox, useTargetClass } from './TourContext.jsx'
import { D } from './strings.js'
import useStudyFetch from './useStudyFetch.js'
import { ciText, plainNumber, typeName } from './view.js'

// Data: what has been collected, by kind of participant. GET /api/studies/:id/data returns
// counts and aggregate numbers only, never a participant id.
export default function DataPage() {
  const { id, onUnauthorized } = useOutletContext()
  const load = useCallback((options) => api.studyData(id, options), [id])
  const { status, data, code } = useStudyFetch(load, onUnauthorized)
  const typesClass = useTargetClass('tour-data-types')

  return (
    <>
      <h1>{D.dataHeading}</h1>
      <p className="lead">{D.dataLead}</p>
      {status === 'loading' && <p className="muted">{D.loadingStudy}</p>}
      {/* The tour box is outside the branch that needs the data: a failed or rate-limited read
          must not leave the tour open with nothing to show on this step. */}
      <TourBox target="tour-data-types" />
      {status === 'error' && (
        <p role="alert" className="error-text">
          {code === 429 ? D.dataRateLimited : D.dataFailed}
        </p>
      )}
      {data && (
        <>
          <section className={`box ${typesClass}`} aria-labelledby="data-sessions">
            <h2 id="data-sessions">{D.sessionsHeading}</h2>
            {data.sessions.length === 0 ? (
              <p>{D.dataEmpty}</p>
            ) : (
              <div className="table-scroll">
                <table className="plain results">
                  <thead>
                    <tr>
                      <th scope="col">{D.colParticipants}</th>
                      <th scope="col" className="num">
                        {D.colInProgress}
                      </th>
                      <th scope="col" className="num">
                        {D.colComplete}
                      </th>
                      <th scope="col" className="num">
                        {D.colScreenedOut}
                      </th>
                      <th scope="col" className="num">
                        {D.colTotal}
                      </th>
                      <th scope="col" className="num">
                        {D.colExcluded}
                      </th>
                      <th scope="col" className="num">
                        {D.colKept}
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.sessions.map((r) => (
                      <tr key={r.participant_type}>
                        <th scope="row">
                          {typeName(r.participant_type)}{' '}
                          <Tag>{D.typeTags[r.participant_type] ?? r.participant_type}</Tag>
                        </th>
                        <td className="num">{r.in_progress}</td>
                        <td className="num">{r.complete}</td>
                        <td className="num">{r.screened_out}</td>
                        <td className="num">{r.total}</td>
                        <td className="num">{r.excluded}</td>
                        <td className="num">{r.kept}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            <p className="caption">{D.sessionsCaption}</p>
            {data.config_hashes.length > 1 && (
              <p className="caption">{D.otherVersions(data.config_hashes.length)}</p>
            )}
            {data.unreadable > 0 && <p className="caption">{D.unreadableNote(data.unreadable)}</p>}
            <p className="prov">
              {D.dataProvenance(data.mode, `v${data.version}`, data.config_hash.slice(0, 6))}
            </p>
          </section>

          <section className="box" aria-labelledby="data-reasons">
            <h2 id="data-reasons">{D.reasonsHeading}</h2>
            <p className="muted small">{D.reasonsLead}</p>
            {data.reasons.length === 0 ? (
              <p>{D.reasonsEmpty}</p>
            ) : (
              <div className="table-scroll">
                <table className="plain results">
                  <thead>
                    <tr>
                      <th scope="col">{D.colParticipants}</th>
                      <th scope="col">{D.colKind}</th>
                      <th scope="col">{D.colName}</th>
                      <th scope="col" className="num">
                        {D.colSessions}
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.reasons.map((r) => (
                      <tr key={`${r.participant_type}-${r.kind}-${r.name}`}>
                        <th scope="row">{typeName(r.participant_type)}</th>
                        <td>{D.kindWords[r.kind]}</td>
                        <td>
                          <code>{r.name}</code>
                        </td>
                        <td className="num">{r.sessions}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>

          {data.arms.length > 0 ? (
            <>
              <section className="box" aria-labelledby="data-arms">
                <ArmsTable arms={data.arms} headingId="data-arms" />
                <ComparisonsList comparisons={data.comparisons} />
              </section>
              <section className="box" aria-labelledby="data-arm-accuracy">
                <h2 id="data-arm-accuracy">{D.dataArmsHeading}</h2>
                <p className="muted small">{D.dataArmsLead}</p>
                {data.arm_accuracy.length === 0 ? (
                  <p>{D.dataArmsEmpty}</p>
                ) : (
                  <div className="table-scroll">
                    <table className="plain results">
                      <thead>
                        <tr>
                          <th scope="col">{D.colParticipants}</th>
                          <th scope="col">{D.armsColArm}</th>
                          <th scope="col" className="num">
                            {D.colAccuracy}
                          </th>
                          <th scope="col" className="num">
                            {D.colCi}
                          </th>
                          <th scope="col" className="num">
                            {D.colRowsN}
                          </th>
                          <th scope="col" className="num">
                            {D.colResponses}
                          </th>
                        </tr>
                      </thead>
                      <tbody>
                        {data.arm_accuracy.map((r) => (
                          <tr key={`${r.participant_type}-${r.arm}`}>
                            <th scope="row">{typeName(r.participant_type)}</th>
                            <td>
                              <code>{r.arm}</code>
                            </td>
                            <td className="num">{plainNumber(r.accuracy_pp)}</td>
                            <td className="num">{ciText(r.ci_low_pp, r.ci_high_pp)}</td>
                            <td className="num">{r.n}</td>
                            <td className="num">{r.n_responses}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </section>
            </>
          ) : (
            <section className="box" aria-labelledby="data-accuracy">
              <h2 id="data-accuracy">{D.dataAccuracyHeading}</h2>
              <p className="muted small">{D.dataAccuracyLead}</p>
              {data.accuracy.length === 0 ? (
                <p>{D.dataAccuracyEmpty}</p>
              ) : (
                <div className="table-scroll">
                  <table className="plain results">
                    <thead>
                      <tr>
                        <th scope="col">{D.colParticipants}</th>
                        <th scope="col">{D.colTask}</th>
                        <th scope="col">{D.colCondition}</th>
                        <th scope="col" className="num">
                          {D.colAccuracy}
                        </th>
                        <th scope="col" className="num">
                          {D.colCi}
                        </th>
                        <th scope="col" className="num">
                          {D.colRowsN}
                        </th>
                        <th scope="col" className="num">
                          {D.colResponses}
                        </th>
                      </tr>
                    </thead>
                    <tbody>
                      {data.accuracy.map((r) => (
                        <tr key={`${r.participant_type}-${r.task_type}-${r.aided}`}>
                          <th scope="row">{typeName(r.participant_type)}</th>
                          <td>
                            <code>{r.task_type}</code>
                          </td>
                          <td>{r.condition}</td>
                          <td className="num">{plainNumber(r.accuracy_pp)}</td>
                          <td className="num">{ciText(r.ci_low_pp, r.ci_high_pp)}</td>
                          <td className="num">{r.n}</td>
                          <td className="num">{r.n_responses}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
          )}
        </>
      )}
    </>
  )
}
