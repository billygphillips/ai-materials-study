import assert from 'node:assert/strict'
import { test } from 'node:test'
import {
  decisionsFor,
  describeRecord,
  emptyText,
  explainAvailable,
  notShownText,
  panelRecords,
} from './explain.js'

const record = (extra = {}) => ({
  step_kind: 'item',
  step: null,
  task_type: 'truth_chain',
  aided: true,
  aid_source: 'ai',
  response_ms: 41250,
  ...extra,
})

test('explain mode is available only in a demo whose state says so', () => {
  assert.equal(explainAvailable({ mode: 'demo', explain_mode: true }), true)
  assert.equal(explainAvailable({ mode: 'demo', explain_mode: false }), false)
  assert.equal(explainAvailable({ mode: 'live', explain_mode: true }), false) // never in live
  assert.equal(explainAvailable({ mode: 'live', explain_mode: false }), false)
  assert.equal(explainAvailable({ explain_mode: true }), false)
  assert.equal(explainAvailable(null), false)
})

test('an open step has no record of its own; a puzzle shows an earlier one separately', () => {
  const recorded = [
    record({ step_kind: 'consent' }),
    record({ step: 'attention', response_ms: 1 }),
    record({ step_kind: 'recall' }),
  ]
  const puzzle = panelRecords(recorded, 'item')
  assert.equal(puzzle.current, null) // nothing under "recorded at this step"
  assert.equal(puzzle.earlier.step, 'attention') // only under the earlier-step label
  for (const kind of ['consent', 'instructions', 'comprehension', 'recall', 'final', 'complete']) {
    assert.deepEqual(panelRecords(recorded, kind), { current: null, earlier: null })
  }
  assert.equal(panelRecords(undefined, 'item').earlier, null)
})

test('the practice-feedback screen shows the practice record just stored', () => {
  const recorded = [record({ step_kind: 'practice', response_ms: 5 })]
  assert.equal(panelRecords(recorded, 'practice_feedback').current.response_ms, 5)
  // not when the latest record is something else
  assert.equal(panelRecords([record()], 'practice_feedback').current, null)
})

test('a record is shown with the stored field names and nothing else', () => {
  const text = describeRecord(
    record({ correct: true, chosen_option: 'B', answer: 'B', scratch_text: 'x', score: 1 }),
  )
  assert.deepEqual(Object.keys(JSON.parse(text)), [
    'step_kind',
    'task_type',
    'aided',
    'aid_source',
    'response_ms',
  ])
  for (const word of ['correct', 'chosen_option', 'answer', 'scratch', 'score']) {
    assert.ok(!text.includes(word), `${word} must not be shown`)
  }
})

test('an answered attention record is labelled as the API labels it', () => {
  const shown = JSON.parse(describeRecord(record({ step: 'attention', task_type: null })))
  assert.equal(shown.step, 'attention')
  assert.equal(shown.task_type, null)
})

test('browser events are mentioned only when the study logs some', () => {
  assert.ok(!notShownText([]).includes('browser events'))
  assert.ok(!notShownText(undefined).includes('browser events'))
  assert.match(notShownText(['paste', 'blur']), /browser events: paste, blur/)
})

test('the puzzle record sentence mentions the scratch pad only when the study stores it', () => {
  for (const kind of ['item', 'practice']) {
    assert.ok(!emptyText(kind, false).includes('scratch pad'))
    assert.ok(!emptyText(kind).includes('scratch pad'))
    assert.match(emptyText(kind, true), /text you type in the scratch pad are stored too/)
    assert.match(emptyText(kind, true), /step_kind, task_type, aided, aid_source, response_ms/)
  }
  assert.match(emptyText('consent', true), /agreement/)
  assert.match(emptyText('unknown_kind'), /Nothing has been recorded/)
})

test('the practice-feedback note does not claim an answer is "correct" next to the feedback', () => {
  const note = notShownText(['paste'], 'practice_feedback')
  assert.match(note, /never scored/)
  assert.match(note, /browser events: paste/)
  assert.ok(!/is correct is worked out/.test(note))
})

test('the design decisions shown are those of the screen, as plain strings only', () => {
  const data = {
    decisions: ['now'],
    decisions_by_kind: { item: ['an item line'], practice: ['a practice line'] },
  }
  assert.deepEqual(decisionsFor(data, 'item'), ['an item line'])
  // the local practice-feedback screen uses the practice list, not the next step's
  assert.deepEqual(decisionsFor(data, 'practice_feedback'), ['a practice line'])
  // an unknown kind falls back to the list for the step the server is on
  assert.deepEqual(decisionsFor(data, 'other'), ['now'])
  assert.deepEqual(decisionsFor({ decisions: ['a', 1, '', { html: 'x' }] }, 'item'), ['a'])
  assert.deepEqual(decisionsFor(null, 'item'), [])
  assert.deepEqual(decisionsFor({ decisions: 'not a list' }, 'item'), [])
})

test('in a study with aid arms the source is never shown, even if a record carries it', () => {
  const record = {
    step_kind: 'item',
    task_type: 'a',
    aided: true,
    aid_source: 'ai',
    response_ms: 900,
  }
  assert.match(describeRecord(record), /aid_source/)
  const hidden = describeRecord(record, { armsHidden: true })
  assert.doesNotMatch(hidden, /aid_source|"ai"/)
  assert.match(hidden, /task_type/)
})
