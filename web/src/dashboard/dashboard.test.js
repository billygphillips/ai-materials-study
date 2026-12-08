import assert from 'node:assert/strict'
import { test } from 'node:test'
import {
  accuracyChart,
  armsAccuracyChart,
  armsEffectAlt,
  armsEffectChart,
  effectChart,
  plain,
  powerChart,
} from './chartSpecs.js'
import { D } from './strings.js'
import {
  CLOSED,
  TOUR_LENGTH,
  TOUR_STEPS,
  actionForKey,
  canAdvance,
  stepFromQuery,
  tourReducer,
} from './tour.js'
import {
  accuracyByTask,
  accuracyCaption,
  armAccuracy,
  armBalanceSentence,
  armByTaskText,
  armComparisons,
  armDecision,
  armsAccuracyCaption,
  armsEffectCaption,
  balanceSentence,
  comparisonName,
  ciText,
  assumptionRows,
  effectCaption,
  mcMargin,
  needsText,
  powerAlt,
  powerRequest,
  powerSentences,
  powerText,
  provenanceText,
  signed,
} from './view.js'

const row = (exclusions, est, low, high, n) => ({
  participant_type: 'simulated',
  exclusions,
  estimate_pp: est,
  ci_low_pp: low,
  ci_high_pp: high,
  n,
})
const response = (low, high) => ({
  true_effect_pp: 10,
  estimates: [row('without', 8.1, 2.9, 13.2, 200), row('with', 9.4, low, high, 188)],
  accuracy: [
    {
      participant_type: 'simulated',
      task_type: 'a',
      aided: false,
      condition: 'No aid',
      accuracy_pp: 55,
      ci_low_pp: 50,
      ci_high_pp: 60,
      n: 9,
      n_responses: 18,
    },
    {
      participant_type: 'simulated',
      task_type: 'a',
      aided: true,
      condition: 'AI-written strategy',
      accuracy_pp: 70,
      ci_low_pp: 65,
      ci_high_pp: 75,
      n: 9,
      n_responses: 18,
    },
    {
      participant_type: 'simulated',
      task_type: 'b',
      aided: false,
      condition: 'No aid',
      accuracy_pp: 60,
      ci_low_pp: 50,
      ci_high_pp: 70,
      n: 9,
      n_responses: 18,
    },
    {
      participant_type: 'simulated',
      task_type: 'b',
      aided: true,
      condition: 'AI-written strategy',
      accuracy_pp: 65,
      ci_low_pp: 55,
      ci_high_pp: 75,
      n: 9,
      n_responses: 18,
    },
  ],
})

test('numbers are signed with a real minus and one decimal', () => {
  assert.equal(signed(9.44), '+9.4')
  assert.equal(signed(-3.6), '−3.6')
  assert.equal(signed(-0.01), '0.0')
  assert.equal(ciText(4.14, 14.6), '4.1 to 14.6')
  assert.equal(ciText(null, null), D.noInterval)
})

test('the caption says whether the interval covers the true effect', () => {
  assert.match(effectCaption(response(4.1, 14.6)), /so the interval covers it/)
  assert.match(effectCaption(response(11, 15)), /does not cover it/)
})

test('the accuracy caption counts task types and names overlapping intervals', () => {
  assert.equal(accuracyByTask(response(1, 2)).length, 2)
  const text = accuracyCaption(response(1, 2))
  assert.match(text, /higher with the AI-written strategy for 2 of 2 task types/)
  assert.match(text, /overlap for b/)
  assert.doesNotMatch(text, /overlap for a/)
})

test('the provenance line has the parts the style guide lists', () => {
  const text = provenanceText({
    data: 'demo',
    n: 200,
    seed: 42,
    study_id: 'strategy_demo',
    version: '0.1.0',
    config_hash: '6baf6b1234',
    aid_source: 'ai',
  })
  assert.equal(
    text,
    'Demo data · simulated people, n = 200 (seed 42) · strategy_demo v0.1.0 · 6baf6b · aids: ai · About the data',
  )
})

test('the balance sentence notices unequal counts', () => {
  const even = {
    per_task: { a: { aided_cells: 9, unaided_cells: 9, position_counts: [6, 6, 6] } },
    per_condition: {},
    first_block_aided_share: 0.5,
  }
  assert.equal(balanceSentence(even), D.balanced)
  const uneven = structuredClone(even)
  uneven.per_task.a.position_counts = [8, 5, 5]
  assert.equal(balanceSentence(uneven), D.notBalanced)
  assert.equal(
    balanceSentence({ per_task: {}, per_condition: { x: 1, y: 1 }, first_block_aided_share: null }),
    D.balancedBetween,
  )
})

test('the effect chart has a dashed true-value line, no legend and no mode bar', () => {
  const r = response(4.1, 14.6)
  const spec = effectChart({ withRow: r.estimates[1], withoutRow: r.estimates[0], trueEffect: 10 })
  const dashed = spec.layout.shapes.find((s) => s.line.dash === 'dash')
  assert.equal(dashed.x0, 10)
  assert.equal(dashed.x1, 10)
  assert.equal(spec.layout.showlegend, false)
  assert.equal(spec.config.displayModeBar, false)
  const points = spec.data.filter((t) => t.mode === 'markers')
  assert.equal(points.length, 2)
  assert.deepEqual(points[0].x, [9.4])
  assert.equal(points[0].error_x.array[0], 14.6 - 9.4)
  assert.equal(points[0].error_x.arrayminus[0], 9.4 - 4.1)
})

test('the accuracy chart puts each task type on its own rows, aid in blue and no aid in grey', () => {
  const spec = accuracyChart(accuracyByTask(response(1, 2)))
  const points = spec.data.filter((t) => t.mode === 'markers')
  assert.equal(points.length, 4)
  assert.deepEqual(
    points.map((p) => p.marker.color),
    ['#8a929c', '#1565c0', '#8a929c', '#1565c0'],
  )
  assert.deepEqual(spec.layout.yaxis.ticktext, ['a', 'b'])
})

test('labels from a config are shown as text, not markup', () => {
  assert.equal(plain('<b>x</b> & y'), '&lt;b&gt;x&lt;/b&gt; &amp; y')
  const spec = accuracyChart([{ task: '<img src=x>', aided: null, unaided: null }])
  assert.equal(spec.layout.yaxis.ticktext[0], '&lt;img src=x&gt;')
})

test('the tour has eleven steps: Design, Results, then Setup, Data, Power and Export', () => {
  assert.equal(TOUR_LENGTH, 11)
  assert.deepEqual(
    TOUR_STEPS.map((s) => s.page),
    [
      'design',
      'design',
      'design',
      'results',
      'results',
      'results',
      'results',
      'setup',
      'data',
      'power',
      'export',
    ],
  )
  assert.equal(new Set(TOUR_STEPS.map((s) => s.target)).size, TOUR_LENGTH)
  assert.ok(TOUR_STEPS.every((s) => s.title && s.body))
})

test('the reducer moves through the steps and closes after the last', () => {
  let s = tourReducer(CLOSED, { type: 'start', at: 0 })
  assert.equal(s.step, 0)
  s = tourReducer(s, { type: 'back' })
  assert.equal(s.step, 0)
  s = tourReducer(s, { type: 'next' })
  assert.equal(s.step, 1)
  s = tourReducer({ step: TOUR_LENGTH - 1 }, { type: 'next' })
  assert.equal(s.step, null)
  assert.equal(tourReducer({ step: 3 }, { type: 'end' }).step, null)
  assert.equal(tourReducer(CLOSED, { type: 'start', at: 99 }).step, TOUR_LENGTH - 1)
})

test('the action step waits for Generate', () => {
  const action = TOUR_STEPS.findIndex((s) => s.action)
  assert.equal(action, 3)
  assert.equal(canAdvance(action, false), false)
  assert.equal(canAdvance(action, true), true)
  assert.equal(canAdvance(0, false), true)
})

test('keys: arrows move, Escape closes, form controls keep their arrows', () => {
  const key = (k, extra = {}) => actionForKey({ key: k, ...extra }, { step: 3, generated: false })
  assert.equal(key('Escape'), 'end')
  assert.equal(key('ArrowRight'), null) // action step not done
  assert.equal(actionForKey({ key: 'ArrowRight' }, { step: 3, generated: true }), 'next')
  assert.equal(key('ArrowLeft'), 'back')
  assert.equal(actionForKey({ key: 'ArrowLeft' }, { step: 0, generated: false }), null)
  assert.equal(key('ArrowLeft', { targetTag: 'input' }), null)
  assert.equal(key('ArrowLeft', { ctrlKey: true }), null)
  assert.equal(actionForKey({ key: 'Escape' }, { step: null, generated: false }), null)
})

test('"?tour=N" starts at step N', () => {
  assert.equal(stepFromQuery('4'), 3)
  assert.equal(stepFromQuery('0'), null)
  assert.equal(stepFromQuery('11'), 10)
  assert.equal(stepFromQuery('12'), null)
  assert.equal(stepFromQuery('x'), null)
  assert.equal(stepFromQuery(null), null)
})

// ---- Power

const point = (n, power, reps = 500) => {
  const detections = Math.round(power * reps)
  return { n, power, ci_low: power - 0.03, ci_high: power + 0.03, detections, reps }
}
const single = (planned = 140) => ({
  planned_n: planned,
  target: 0.8,
  rule: 'A rule.',
  source: 'precomputed',
  series: [
    {
      name: 'aid vs no aid',
      kind: 'single',
      true_pp: 10,
      smallest: false,
      points: [point(100, 0.69), point(120, 0.77), point(140, 0.83), point(160, 0.9)],
      n_for_target: 140,
      at_planned: point(140, 0.83),
    },
  ],
  assumptions: {
    effect_pp: 10,
    arm_effects_pp: null,
    baseline: '0.6',
    person_sd_pp: 8,
    inattentive: 0.05,
    too_fast: 0.03,
    quitting: 0.05,
    undeclared_bot: 0.02,
    reps: 500,
    runs_per_seed: 500,
    seeds: [1],
    n_boot: 1000,
  },
})

test('power sentences give the planned n, the smallest n for the target and the error', () => {
  const text = powerSentences(single()).join(' ')
  assert.match(
    text,
    /planned n of 140, power for aid vs no aid is 83\.0% \(95% interval 80\.0% to 86\.0%/,
  )
  assert.match(text, /smallest n on this curve whose estimated power reaches 80% is 140/)
  assert.match(text, /500 simulated studies, so it has simulation error/)
  assert.doesNotMatch(text, /rough/)
})

test('power sentences are honest when the interval dips under the target or the curve is rough', () => {
  const near = single()
  near.series[0].at_planned = { ...point(140, 0.81), ci_low: 0.77 }
  assert.match(
    powerSentences(near).join(' '),
    /lower end of the interval at the planned n is under 80%: power there could be as low as 77\.0%/,
  )
  const below = single()
  below.series[0].at_planned = point(140, 0.7)
  below.series[0].n_for_target = null
  const text = powerSentences(below).join(' ')
  assert.match(text, /planned n is below 80% estimated power/)
  assert.match(text, /No n on this curve reaches an estimated 80% power/)
  const rough = single()
  rough.series[0].points = rough.series[0].points.map((p) => ({ ...p, reps: 8 }))
  assert.match(
    powerSentences(rough).join(' '),
    /Only 8 simulated studies per n: this curve is rough/,
  )
  const off = single(150)
  off.series[0].at_planned = null
  assert.match(powerSentences(off).join(' '), /planned n of 150 is not one of the n values/)
})

test('the Monte Carlo margin shrinks with the number of runs', () => {
  assert.equal(mcMargin(500), '3.5')
  assert.equal(mcMargin(2400), '1.6')
  assert.ok(Number(mcMargin(8)) > 20)
})

test('the power chart marks the planned n and the target, and labels come out as text', () => {
  const power = single()
  power.series[0].name = '<b>x</b>'
  const spec = powerChart({ series: power.series, plannedN: 140, target: 0.8 })
  const lines = spec.layout.shapes.filter((s) => s.type === 'line')
  assert.ok(lines.some((s) => s.x0 === 140 && s.x1 === 140))
  assert.ok(lines.some((s) => s.y0 === 80 && s.y1 === 80))
  assert.ok(spec.data.some((t) => t.fill === 'tonexty')) // the interval band
  assert.ok(spec.data.every((t) => !String(t.name ?? '').includes('<b>')))
  assert.equal(spec.layout.yaxis.range[1], 100)
  assert.ok(spec.layout.yaxis.range[0] < 0) // the 0% tick stays clear of the x labels
  assert.match(
    powerAlt(single()),
    /69% at n 100 to 90% at n 160, 83% at the planned n.*The planned n is 140; the target is 80% power/,
  )
})

test('with several comparisons the smallest declared contrast is drawn last, on top', () => {
  const a = single().series[0]
  const series = [
    { ...a, name: 'b vs a', smallest: true, kind: 'declared' },
    { ...a, name: 'a vs none', kind: 'arm_vs_no_aid' },
  ]
  const spec = powerChart({ series, plannedN: 140, target: 0.8 })
  const named = spec.data.filter((t) => t.mode === 'lines+markers').map((t) => t.name)
  assert.deepEqual(named, ['a vs none', 'b vs a'])
})

test('assumption rows list what the simulation put in', () => {
  const rows = Object.fromEntries(assumptionRows(single().assumptions, single()))
  assert.equal(rows[D.rowEffect], '+10 points')
  assert.equal(rows[D.rowReps], '500')
  assert.equal(rows[D.rowProblem], '5% inattentive, 3% too fast, 5% who quit, 2% undeclared bots')
  const arms = single()
  arms.assumptions = { ...arms.assumptions, effect_pp: null, arm_effects_pp: { a: 12, b: 4 } }
  const armRows = Object.fromEntries(assumptionRows(arms.assumptions, arms))
  assert.equal(armRows[D.rowArmEffects], 'a +12, b +4; no aid is 0 points')
  assert.deepEqual(assumptionRows(null, arms), [])
  assert.equal(powerText(point(100, 0.5)), '50.0% (47.0% to 53.0%)')
})

test('the small-check form is validated against the limits before anything is sent', () => {
  const limits = { max_n: 160, min_n: 20, max_points: 4, max_reps: 12, n_boot: 1000, arms: [] }
  const ok = { effect: '10', arms: {}, ns: '40, 80,120', reps: '8', seed: '1' }
  assert.deepEqual(powerRequest(ok, limits).body, {
    ns: [40, 80, 120],
    reps: 8,
    seed: 1,
    effect_pp: 10,
  })
  for (const bad of [
    { ns: '10' },
    { ns: '40, 80, 120, 140, 160' },
    { ns: '40;80' },
    { ns: '' },
    { reps: '13' },
    { reps: '0' },
    { seed: '-1' },
    { seed: '99999999999' },
    { effect: '31' },
    { effect: '' },
  ]) {
    const { errors } = powerRequest({ ...ok, ...bad }, limits)
    assert.ok(errors && Object.keys(errors).length === 1, JSON.stringify(bad))
  }
  const withArms = { ...limits, arms: ['a', 'b'] }
  const armsForm = { ...ok, arms: { a: '12', b: '4' } }
  assert.deepEqual(powerRequest(armsForm, withArms).body.arm_effects_pp, { a: 12, b: 4 })
  assert.ok(powerRequest({ ...armsForm, arms: { a: '12' } }, withArms).errors['arm:b'])
})

test('a rough check never reads like a sample size', () => {
  const rough = { ...single(), source: 'on_demand' }
  rough.series[0].points = rough.series[0].points.map((p) => ({ ...p, reps: 12 }))
  rough.series[0].at_planned = {
    ...rough.series[0].at_planned,
    reps: 12,
    ci_low: 0.646,
    ci_high: 0.985,
  }
  const text = powerSentences(rough).join(' ')
  assert.doesNotMatch(text, /smallest n/)
  assert.doesNotMatch(text, /a little/)
  assert.match(text, /rough check only\. The planned n comes from the stored curve/)
  assert.match(text, /95% interval 64\.6% to 98\.5%/)
  assert.match(D.onDemandLead(160, 4, 12), /a rough check only/)
  assert.doesNotMatch(D.onDemandLead(160, 4, 12), /for planning only/)
})

test('when the first n already reaches the target the page says "or fewer"', () => {
  const first = single()
  first.series[0].n_for_target = 100
  first.series[0].points[0] = point(100, 0.85)
  assert.match(
    powerSentences(first).join(' '),
    /already reaches 80% at 100, the smallest n on this curve, so 100 or fewer/,
  )
  assert.equal(needsText(first.series[0]), '100 or fewer')
  assert.equal(needsText(single().series[0]), '140')
  assert.equal(needsText({ n_for_target: null, points: [] }), D.neverReaches)
})

test('the seed row shows every seed that was added up', () => {
  const arms = single()
  arms.assumptions = { ...arms.assumptions, reps: 2400, runs_per_seed: 600, seeds: [1, 2, 3, 4] }
  const rows = Object.fromEntries(assumptionRows(arms.assumptions, arms))
  assert.equal(rows[D.rowSeed], '1 to 4 (600 simulated studies each)')
  assert.equal(rows[D.rowReps], '2400')
  assert.equal(Object.fromEntries(assumptionRows(single().assumptions, single()))[D.rowSeed], '1')
})

// ---- aid arms

const comparison = (name, a, b, exclusions, est, low, high, pHolm, significant) => ({
  participant_type: 'simulated',
  exclusions,
  kind: 'arm_vs_no_aid',
  name,
  arm_a: a,
  arm_b: b,
  true_difference_pp: 12,
  estimate_pp: est,
  ci_low_pp: low,
  ci_high_pp: high,
  p_holm: pHolm,
  significant,
  n: 60,
  n_excluded: 0,
  note: '',
})
const armsResponse = () => ({
  arms: {
    comparisons: [
      comparison(
        'ai_strategy vs no_aid',
        'ai_strategy',
        'no_aid',
        'with',
        11.2,
        3.1,
        19.0,
        0.01,
        true,
      ),
      comparison(
        'generic_tip vs no_aid',
        'generic_tip',
        'no_aid',
        'with',
        4.0,
        -3.5,
        11.0,
        0.9,
        false,
      ),
      comparison(
        'ai_strategy vs no_aid',
        'ai_strategy',
        'no_aid',
        'without',
        9.0,
        1.0,
        17.0,
        0.04,
        true,
      ),
    ],
    accuracy: [
      {
        participant_type: 'simulated',
        arm: 'ai_strategy',
        short_label: 'ai strategy',
        accuracy_pp: 72,
        ci_low_pp: 65,
        ci_high_pp: 79,
        n: 50,
        n_responses: 100,
      },
      {
        participant_type: 'simulated',
        arm: 'no_aid',
        short_label: 'no aid',
        accuracy_pp: 60,
        ci_low_pp: 52,
        ci_high_pp: 68,
        n: 50,
        n_responses: 100,
      },
    ],
  },
})

test('arm comparisons are picked per type and exclusion setting, and decided by Holm', () => {
  const data = armsResponse()
  assert.equal(armComparisons(data).length, 2)
  assert.equal(armComparisons(data, 'simulated', 'without').length, 1)
  assert.equal(armComparisons(data, 'human').length, 0)
  const [first, second] = armComparisons(data)
  assert.equal(armDecision(first), D.decisionSignificant)
  assert.equal(armDecision(second), D.decisionNot)
  // The CI of the second row crosses 0 and so is the unadjusted interval: the decision is the
  // adjusted p-value's, not the interval's.
  assert.equal(comparisonName(first), 'ai strategy vs no aid')
  assert.match(armsEffectCaption(data), /1 of 2 planned comparisons are significant after Holm/)
  assert.match(D.armsHolmNote, /not adjusted/)
  assert.match(D.armsHolmNote, /Holm-adjusted p-value/)
})

test('the arm accuracy caption names the best arm and says it is not the comparison', () => {
  const text = armsAccuracyCaption(armsResponse())
  assert.match(text, /“ai strategy” \(72\.0%\)/)
  assert.match(text, /not the comparisons/)
})

test('arm charts use short distinct labels split over two lines and open points for not significant', () => {
  const rows = armComparisons(armsResponse())
  const spec = armsEffectChart(rows)
  assert.deepEqual(spec.layout.yaxis.ticktext, [
    'ai strategy<br>vs no aid',
    'generic tip<br>vs no aid',
  ])
  assert.equal(new Set(spec.layout.yaxis.ticktext).size, 2)
  assert.equal(spec.data[0].marker.color, '#1565c0') // significant: filled
  assert.equal(spec.data[1].marker.color, '#ffffff') // not significant: open
  assert.ok(spec.layout.margin.l <= 110) // fits a phone
  const acc = armsAccuracyChart(armAccuracy(armsResponse()))
  assert.deepEqual(acc.layout.yaxis.ticktext, ['ai strategy', 'no aid'])
  assert.match(
    armsEffectAlt(rows),
    /ai strategy vs no aid \+11\.2 \(95% CI 3\.1 to 19\.0\), significant \(holm\), simulated difference \+12\.0/,
  )
})

test('the arms lead depends on the labels the arms show', () => {
  assert.match(D.armsLeadOneLabel, /one label/)
  assert.match(D.armsLeadManyLabels, /different labels/)
  assert.match(armsEffectCaption(armsResponse()), /open diamonds/)
})

test('the arm balance sentence reads the arm tables and the per-arm cell counts', () => {
  const even = {
    per_task_arm: { a: { x: 3, y: 3 }, b: { x: 3, y: 3 } },
    per_position_arm: { 1: { x: 3, y: 3 } },
    per_condition: {},
  }
  assert.equal(armBalanceSentence(even), D.armBalanced)
  assert.equal(
    armBalanceSentence({ ...even, per_position_arm: { 1: { x: 4, y: 2 } } }),
    D.armNotBalanced,
  )
  assert.equal(
    armBalanceSentence({ per_task_arm: {}, per_position_arm: {}, per_condition: { x: 1, y: 1 } }),
    D.armBalancedBetween,
  )
  assert.equal(armByTaskText({ arm_by_task: { a: 'x', b: 'no_aid' } }), 'a: x; b: no_aid')
})

test('the Data page words for exclusions and flags are defined, and no string key is defined twice', async () => {
  // The Data page's Kind column reads D.kindWords[kind]; a second `kindWords` further down the
  // file used to replace it, so the column was blank.
  assert.equal(D.kindWords.exclusion, 'Exclusion rule')
  assert.equal(D.kindWords.flag, 'Quality flag')
  assert.equal(D.powerKindWords.single, 'aid against no aid')
  const { readFile } = await import('node:fs/promises')
  const source = await readFile(new URL('./strings.js', import.meta.url), 'utf8')
  const keys = [...source.matchAll(/^ {2}([A-Za-z0-9_]+):/gm)].map((m) => m[1])
  const repeated = keys.filter((key, i) => keys.indexOf(key) !== i)
  assert.deepEqual(repeated, [])
})
