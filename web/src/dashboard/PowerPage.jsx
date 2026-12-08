import { useCallback, useMemo, useRef, useState } from 'react'
import { useOutletContext } from 'react-router'
import { api, ApiError } from '../api.js'
import Tag from '../components/Tag.jsx'
import Chart from './Chart.jsx'
import { TourBox, useTargetClass } from './TourContext.jsx'
import { powerChart } from './chartSpecs.js'
import { D } from './strings.js'
import useStudyFetch from './useStudyFetch.js'
import {
  assumptionRows,
  mainSeries,
  needsText,
  pct,
  powerAlt,
  powerRequest,
  powerSentences,
  powerText,
  signed,
} from './view.js'

// Power: how many sessions the planned analysis needs. GET /api/studies/:id/power returns the
// stored curve (computed ahead of time), its assumptions and the planned n; the small check
// below runs a bounded curve on the server (POST, one at a time, rate limited).
export default function PowerPage() {
  const { id, onUnauthorized } = useOutletContext()
  const load = useCallback((options) => api.studyPower(id, options), [id])
  const { status, data } = useStudyFetch(load, onUnauthorized)
  const [run, setRun] = useState({ status: 'idle', data: null, error: '' })
  const curveClass = useTargetClass('tour-power')

  return (
    <>
      <h1>{D.powerHeading}</h1>
      <p className="lead">{D.powerLead}</p>
      {status === 'loading' && <p className="muted">{D.loadingStudy}</p>}
      {status === 'error' && (
        <p role="alert" className="error-text">
          {D.powerFailed}
        </p>
      )}
      {data && (
        <>
          <TourBox target="tour-power" />
          <section className={`box ${curveClass}`} aria-labelledby="power-curve">
            <h2 id="power-curve">{D.powerCurveHeading}</h2>
            {data.source === 'precomputed' ? <CurveView power={data} /> : <p>{D.powerNoCurve}</p>}
          </section>

          {data.source === 'precomputed' && (
            <>
              <Assumptions power={data} />
              <Reproduce power={data} />
            </>
          )}

          <OnDemand
            id={id}
            power={data}
            run={run}
            setRun={setRun}
            onUnauthorized={onUnauthorized}
          />
        </>
      )}
    </>
  )
}

// The chart, the sentences under it, the comparisons table (arm studies) and the numbers.
function CurveView({ power }) {
  const spec = useMemo(
    () => powerChart({ series: power.series, plannedN: power.planned_n, target: power.target }),
    [power],
  )
  const main = mainSeries(power)
  const several = power.series.length > 1
  return (
    <>
      <p className="muted small">{D.powerCurveLead(main.name)}</p>
      <Chart spec={spec} label={powerAlt(power)} />
      <ul className="plain-list" data-testid="power-sentences">
        {powerSentences(power).map((text) => (
          <li key={text}>{text}</li>
        ))}
      </ul>
      {several && <Contrasts power={power} />}
      <details className="numbers">
        <summary>{D.powerTable}</summary>
        <NumbersTable power={power} />
      </details>
    </>
  )
}

function Contrasts({ power }) {
  const target = Math.round(power.target * 100)
  const rough = power.source === 'on_demand'
  return (
    <>
      <h3>{D.contrastsHeading}</h3>
      <p className="muted small">{D.contrastsLead(power.planned_n)}</p>
      <div className="table-scroll">
        <table className="plain results" data-testid="contrasts">
          <thead>
            <tr>
              <th scope="col">{D.colComparison}</th>
              <th scope="col">{D.colKindPower}</th>
              <th scope="col" className="num">
                {D.colTrueDiff}
              </th>
              <th scope="col" className="num">
                {D.colPowerPlanned}
              </th>
              {!rough && (
                <th scope="col" className="num">
                  {D.colNeeds} ({target}%)
                </th>
              )}
            </tr>
          </thead>
          <tbody>
            {power.series.map((s) => (
              <tr key={s.name}>
                <th scope="row">
                  <code>{s.name}</code> {s.smallest && <Tag>{D.smallestTag}</Tag>}
                </th>
                <td>{D.powerKindWords[s.kind]}</td>
                <td className="num">{s.true_pp === null ? '-' : signed(s.true_pp, 0)}</td>
                <td className="num">{s.at_planned ? powerText(s.at_planned) : D.notOnGrid}</td>
                {!rough && <td className="num">{needsText(s)}</td>}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  )
}

function NumbersTable({ power }) {
  const ns = [...new Set(power.series.flatMap((s) => s.points.map((p) => p.n)))].sort(
    (a, b) => a - b,
  )
  return (
    <div className="table-scroll">
      <table className="plain results">
        <thead>
          <tr>
            <th scope="col" className="num">
              {D.colSessionsN}
            </th>
            {power.series.map((s) => (
              <th key={s.name} scope="col" className="num">
                {s.name}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {ns.map((n) => (
            <tr key={n}>
              <th scope="row" className="num">
                {n}
                {n === power.planned_n ? ` (${D.powerPlannedRow})` : ''}
              </th>
              {power.series.map((s) => {
                const p = s.points.find((x) => x.n === n)
                return (
                  <td key={s.name} className="num">
                    {p ? powerText(p) : '-'}
                  </td>
                )
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function Assumptions({ power }) {
  const rows = assumptionRows(power.assumptions, power)
  return (
    <section className="box" aria-labelledby="power-assumptions">
      <h2 id="power-assumptions">{D.assumptionsHeading}</h2>
      <p className="muted small">{D.assumptionsLead}</p>
      {rows.length === 0 ? (
        <p>{D.assumptionsNone}</p>
      ) : (
        <div className="table-scroll">
          <table className="plain kv wide">
            <tbody>
              {rows.map(([label, text]) => (
                <tr key={label}>
                  <th scope="row">{label}</th>
                  <td>{text}</td>
                </tr>
              ))}
              {power.curve_file && (
                <tr>
                  <th scope="row">{D.rowCurveFile}</th>
                  <td>
                    <code>{power.curve_file}</code>
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}

function Reproduce({ power }) {
  if (power.reproduce.length === 0) return null
  return (
    <section className="box" aria-labelledby="power-reproduce">
      <h2 id="power-reproduce">{D.reproduceHeading}</h2>
      <p className="muted small">{D.reproduceLead}</p>
      {/* Focusable so the long command can be scrolled sideways with the keyboard. */}
      <pre className="command" tabIndex={0} aria-label={D.reproduceHeading}>
        {power.reproduce.join('\n')}
      </pre>
    </section>
  )
}

function initialForm(limits) {
  return {
    effect: '10',
    arms: Object.fromEntries(limits.arms.map((name, i) => [name, i === 0 ? '12' : '4'])),
    ns: limits.default_ns.join(', '),
    reps: String(limits.max_reps),
    seed: '1',
  }
}

function OnDemand({ id, power, run, setRun, onUnauthorized }) {
  const limits = power.on_demand
  const [form, setForm] = useState(() => initialForm(limits))
  const [errors, setErrors] = useState({})
  const controller = useRef(null)
  const running = run.status === 'running'

  async function submit(event) {
    event.preventDefault()
    if (running) return
    const checked = powerRequest(form, limits)
    setErrors(checked.errors ?? {})
    if (!checked.body) return
    controller.current?.abort()
    controller.current = new AbortController()
    setRun({ status: 'running', data: null, error: '' })
    try {
      const result = await api.runPower(id, checked.body, { signal: controller.current.signal })
      setRun({ status: 'done', data: result, error: '' })
    } catch (error) {
      if (error.name === 'AbortError') return
      if (error instanceof ApiError && error.status === 401) return onUnauthorized()
      const known = error instanceof ApiError && [422, 429, 503].includes(error.status)
      setRun({ status: 'error', data: null, error: known ? error.message : D.runFailed })
    }
  }

  const field = (key, label, props = {}) => (
    <div className="frow">
      <label htmlFor={`power-${key}`}>{label}</label>
      <input
        id={`power-${key}`}
        className="input mono"
        autoComplete="off"
        value={props.value}
        aria-invalid={Boolean(errors[props.errorKey ?? key])}
        aria-describedby={errors[props.errorKey ?? key] ? `power-${key}-error` : undefined}
        onChange={props.onChange}
      />
      {errors[props.errorKey ?? key] && (
        <span id={`power-${key}-error`} className="error-text small">
          {errors[props.errorKey ?? key]}
        </span>
      )}
    </div>
  )

  return (
    <section className="box" aria-labelledby="power-ondemand">
      <h2 id="power-ondemand">{D.onDemandHeading}</h2>
      <p className="muted small">
        {D.onDemandLead(limits.max_n, limits.max_points, limits.max_reps)}
      </p>
      <form onSubmit={submit} noValidate>
        {limits.arms.length === 0
          ? field('effect', D.fieldPowerEffect, {
              value: form.effect,
              onChange: (e) => setForm({ ...form, effect: e.target.value.trim() }),
            })
          : limits.arms.map((name) => (
              <div key={name}>
                {field(`arm-${name}`, D.fieldArmEffect(name), {
                  errorKey: `arm:${name}`,
                  value: form.arms[name],
                  onChange: (e) =>
                    setForm({ ...form, arms: { ...form.arms, [name]: e.target.value.trim() } }),
                })}
              </div>
            ))}
        {field('ns', D.fieldPowerNs, {
          value: form.ns,
          onChange: (e) => setForm({ ...form, ns: e.target.value }),
        })}
        {field('reps', D.fieldPowerReps, {
          value: form.reps,
          onChange: (e) => setForm({ ...form, reps: e.target.value.trim() }),
        })}
        {field('seed', D.fieldPowerSeed, {
          value: form.seed,
          onChange: (e) => setForm({ ...form, seed: e.target.value.trim() }),
        })}
        <p className="muted small">{D.onDemandAssumptions}</p>
        <div className="actions">
          <button type="submit" className="btn btn-primary" disabled={running}>
            {running ? D.runningPower : D.runPower}
          </button>
        </div>
        <div aria-live="polite" className="sim-status">
          {run.status === 'error' && (
            <p role="alert" className="error-text small">
              {run.error}
            </p>
          )}
        </div>
      </form>
      {run.status === 'done' && (
        <div aria-busy={running} data-testid="power-run">
          <h3>{D.onDemandResult}</h3>
          <p className="muted small">{D.onDemandNote}</p>
          <CurveView power={run.data} />
          <AssumptionsLine power={run.data} />
        </div>
      )}
    </section>
  )
}

function AssumptionsLine({ power }) {
  const rows = assumptionRows(power.assumptions, power)
  return (
    <div className="table-scroll">
      <table className="plain kv wide">
        <tbody>
          {rows.map(([label, text]) => (
            <tr key={label}>
              <th scope="row">{label}</th>
              <td>{text}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
