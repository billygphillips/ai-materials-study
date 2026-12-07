import assert from 'node:assert/strict'
import { test } from 'node:test'
import { accuracyChart, effectChart, plain } from './chartSpecs.js'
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
  balanceSentence,
  ciText,
  effectCaption,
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

test('the tour has ten steps: Design, Results, then Setup, Data and Export', () => {
  assert.equal(TOUR_LENGTH, 10)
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
  assert.equal(stepFromQuery('11'), null)
  assert.equal(stepFromQuery('x'), null)
  assert.equal(stepFromQuery(null), null)
})
