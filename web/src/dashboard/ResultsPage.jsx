import { useMemo, useRef, useState } from 'react'
import { useOutletContext } from 'react-router'
import { api, ApiError } from '../api.js'
import Tag from '../components/Tag.jsx'
import Chart from './Chart.jsx'
import Provenance from './Provenance.jsx'
import { TourBox, useTargetClass } from './TourContext.jsx'
import { accuracyChart, accuracyAlt, effectAlt, effectChart } from './chartSpecs.js'
import { D } from './strings.js'
import {
  accuracyByTask,
  accuracyCaption,
  ciText,
  effectCaption,
  effectRows,
  plainNumber,
  signed,
  typeName,
} from './view.js'

const DEFAULTS = { effect: 10, n: 200, bots: 4, seed: '42' }
const MAX_SEED = 2 ** 31 - 1

// Results: the planned analysis, run on simulated participants until there is real data. The
// simulation runs on the server (POST /api/studies/:id/simulation, bounded and rate limited).
export default function ResultsPage() {
  const { id, design, sim, setSim, onUnauthorized } = useOutletContext()
  const [form, setForm] = useState(() =>
    sim.data
      ? {
          effect: sim.data.params.aid_effect_pp,
          n: sim.data.params.n,
          bots: Math.round(sim.data.params.undeclared_bot * 100),
          seed: String(sim.data.params.seed),
        }
      : DEFAULTS,
  )
  const controller = useRef(null)
  const settingsClass = useTargetClass('tour-settings')
  const effectClass = useTargetClass('tour-effect')
  const typesClass = useTargetClass('tour-types')
  const accuracyClass = useTargetClass('tour-accuracy')

  const seedValid = /^\d+$/.test(form.seed) && Number(form.seed) <= MAX_SEED
  const running = sim.status === 'running'
  const data = sim.status === 'done' ? sim.data : null

  async function generate(event) {
    event.preventDefault()
    if (!seedValid || running) return
    controller.current?.abort()
    controller.current = new AbortController()
    setSim({ status: 'running', data: null, error: '' })
    try {
      const body = {
        n: form.n,
        seed: Number(form.seed),
        aid_effect_pp: form.effect,
        undeclared_bot: form.bots / 100,
      }
      const result = await api.simulate(id, body, { signal: controller.current.signal })
      setSim({ status: 'done', data: result, error: '' })
    } catch (error) {
      if (error.name === 'AbortError') return
      if (error instanceof ApiError && error.status === 401) return onUnauthorized()
      // The API's own sentence for a bound, the rate limit or a busy server; otherwise ours.
      const known = error instanceof ApiError && [422, 429, 503].includes(error.status)
      setSim({ status: 'error', data: null, error: known ? error.message : D.generateFailed })
    }
  }
  function reset() {
    controller.current?.abort()
    setForm(DEFAULTS)
    setSim({ status: 'idle', data: null, error: '' })
  }

  return (
    <>
      <h1>{D.resultsHeading}</h1>
      <p className="lead">{D.resultsLead}</p>

      <div className="ws-cols">
        <div>
          <form onSubmit={generate}>
            <fieldset className={`box ${settingsClass}`} id="simulation-settings">
              <legend>{D.simLegend}</legend>
              <p className="muted small">{D.simLead}</p>
              {design.mode === 'live' && <p className="small">{D.simLiveNote}</p>}
              <Slider
                id="sim-effect"
                label={D.fieldEffect}
                min={-10}
                max={30}
                step={1}
                value={form.effect}
                display={signed(form.effect, 0)}
                onChange={(effect) => setForm({ ...form, effect })}
              />
              <Slider
                id="sim-n"
                label={D.fieldN}
                min={20}
                max={500}
                step={10}
                value={form.n}
                display={String(form.n)}
                onChange={(n) => setForm({ ...form, n })}
              />
              <Slider
                id="sim-bots"
                label={D.fieldBots}
                min={0}
                max={20}
                step={1}
                value={form.bots}
                display={String(form.bots)}
                onChange={(bots) => setForm({ ...form, bots })}
              />
              <div className="frow">
                <label htmlFor="sim-seed">{D.fieldSeed}</label>
                <input
                  id="sim-seed"
                  className="input mono"
                  inputMode="numeric"
                  autoComplete="off"
                  value={form.seed}
                  aria-invalid={!seedValid}
                  aria-describedby={seedValid ? undefined : 'sim-seed-error'}
                  onChange={(event) => setForm({ ...form, seed: event.target.value.trim() })}
                />
                {!seedValid && (
                  <span id="sim-seed-error" className="error-text small">
                    {D.seedInvalid}
                  </span>
                )}
              </div>
              <div className="actions">
                <button type="submit" className="btn btn-primary" disabled={!seedValid || running}>
                  {running ? D.generating : D.generate}
                </button>
                <button type="button" className="btn" onClick={reset}>
                  {D.reset}
                </button>
              </div>
              <div aria-live="polite" className="sim-status">
                {sim.status === 'error' && (
                  <p role="alert" className="error-text small">
                    {sim.error}
                  </p>
                )}
              </div>
            </fieldset>
          </form>
          <TourBox target="tour-settings" />
        </div>

        <div className="results-col" aria-busy={running}>
          <TourBox target="tour-effect" />
          <section className={`box ${effectClass}`} aria-labelledby="effect-heading">
            <h2 id="effect-heading">{D.effectHeading}</h2>
            <p className="muted small">
              {design.design === 'within' ? D.effectWithin : D.effectBetween}
            </p>
            {data?.arms_pooled && (
              <p className="notice small" role="note" data-testid="arms-pooled-note">
                {D.armsPooledNote}
              </p>
            )}
            {data ? <EffectResult data={data} /> : <p className="muted">{D.emptyResults}</p>}
          </section>
        </div>
      </div>

      <TourBox target="tour-types" />
      <section className={`box ${typesClass}`} aria-labelledby="types-heading">
        <h2 id="types-heading">{D.typeHeading}</h2>
        <p className="muted small">{D.typeLead}</p>
        {data ? <TypeResult data={data} /> : <p className="muted">{D.emptyResults}</p>}
      </section>

      <TourBox target="tour-accuracy" />
      <section className={`box ${accuracyClass}`} aria-labelledby="accuracy-heading">
        <h2 id="accuracy-heading">{D.accuracyHeading}</h2>
        <p className="muted small">{D.accuracyLead}</p>
        {data?.arms_pooled && <p className="notice small">{D.armsPooledNote}</p>}
        {data ? <AccuracyResult data={data} /> : <p className="muted">{D.emptyResults}</p>}
      </section>
    </>
  )
}

function Slider({ id, label, min, max, step, value, display, onChange }) {
  return (
    <div className="frow">
      <label htmlFor={id}>{label}</label>
      <input
        id={id}
        type="range"
        min={min}
        max={max}
        step={step}
        value={value}
        onChange={(event) => onChange(Number(event.target.value))}
      />
      <output htmlFor={id} className="mono">
        {display}
      </output>
    </div>
  )
}

function EffectResult({ data }) {
  const { withRow, withoutRow } = effectRows(data)
  const spec = useMemo(
    () => effectChart({ withRow, withoutRow, trueEffect: data.true_effect_pp }),
    [data, withRow, withoutRow],
  )
  const total = data.provenance.n
  const line = (name, row) =>
    row && (
      <tr>
        <th scope="row">{name}</th>
        <td className="num">{signed(row.estimate_pp)}</td>
        <td className="num">{ciText(row.ci_low_pp, row.ci_high_pp)}</td>
        <td className="num">{`${row.n} of ${total}`}</td>
      </tr>
    )
  return (
    <>
      <div className="table-scroll">
        <table className="plain results">
          <caption className="visually-hidden">{D.effectHeading}</caption>
          <thead>
            <tr>
              <th scope="col">{D.colAnalysis}</th>
              <th scope="col" className="num">
                {D.colEstimate}
              </th>
              <th scope="col" className="num">
                {D.colCi}
              </th>
              <th scope="col" className="num">
                {D.colN}
              </th>
            </tr>
          </thead>
          <tbody>
            {line(D.withExclusions, withRow)}
            {line(D.withoutExclusions, withoutRow)}
            <tr>
              <th scope="row">{D.trueEffect}</th>
              <td className="num">{signed(data.true_effect_pp)}</td>
              <td />
              <td />
            </tr>
          </tbody>
        </table>
      </div>
      <Chart
        spec={spec}
        label={effectAlt({ withRow, withoutRow, trueEffect: data.true_effect_pp })}
      />
      <p className="caption">{effectCaption(data)}</p>
      <Provenance provenance={data.provenance} />
    </>
  )
}

function TypeResult({ data }) {
  const types = [...new Set(data.estimates.map((r) => r.participant_type))]
  return (
    <>
      <div className="table-scroll">
        <table className="plain results">
          <thead>
            <tr>
              <th scope="col">{D.colParticipants}</th>
              <th scope="col" className="num">
                {D.colSessions}
              </th>
              <th scope="col" className="num">
                {D.colTypeEffect}
              </th>
              <th scope="col" className="num">
                {D.colCi}
              </th>
            </tr>
          </thead>
          <tbody>
            {types.map((type) => {
              const { withRow } = effectRows(data, type)
              if (!withRow) return null
              return (
                <tr key={type}>
                  <th scope="row">
                    {typeName(type)} <Tag>{D.typeTags[type] ?? type}</Tag>
                  </th>
                  <td className="num">{`${withRow.n} of ${data.provenance.n}`}</td>
                  <td className="num">{signed(withRow.estimate_pp)}</td>
                  <td className="num">{ciText(withRow.ci_low_pp, withRow.ci_high_pp)}</td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
      <p className="caption">{D.typeCaption}</p>
      <Provenance provenance={data.provenance} />
    </>
  )
}

function AccuracyResult({ data }) {
  const groups = useMemo(() => accuracyByTask(data), [data])
  const spec = useMemo(() => accuracyChart(groups), [groups])
  return (
    <>
      <Chart spec={spec} label={accuracyAlt(groups)} />
      <details className="numbers">
        <summary>{D.accuracyTable}</summary>
        <div className="table-scroll">
          <table className="plain results">
            <thead>
              <tr>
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
              {groups.flatMap((g) =>
                [g.unaided, g.aided].filter(Boolean).map((row) => (
                  <tr key={`${g.task}-${row.aided}`}>
                    <th scope="row">
                      <code>{g.task}</code>
                    </th>
                    <td>{row.condition}</td>
                    <td className="num">{plainNumber(row.accuracy_pp)}</td>
                    <td className="num">{ciText(row.ci_low_pp, row.ci_high_pp)}</td>
                    <td className="num">{row.n}</td>
                    <td className="num">{row.n_responses}</td>
                  </tr>
                )),
              )}
            </tbody>
          </table>
        </div>
      </details>
      <p className="caption">{accuracyCaption(data)}</p>
      <Provenance provenance={data.provenance} />
    </>
  )
}
