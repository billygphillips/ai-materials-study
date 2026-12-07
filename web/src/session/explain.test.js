import assert from 'node:assert/strict'
import { test } from 'node:test'
import { describeRecord, explainAvailable, recordForStep } from './explain.js'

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

test('only the current kind of step is shown: the latest record of that kind', () => {
  const recorded = [
    record({ step_kind: 'consent' }),
    record({ response_ms: 1 }),
    record({ step_kind: 'recall' }),
    record({ response_ms: 2 }),
  ]
  assert.equal(recordForStep(recorded, 'item').response_ms, 2)
  assert.equal(recordForStep(recorded, 'recall').step_kind, 'recall')
  assert.equal(recordForStep(recorded, 'final'), null)
  assert.equal(recordForStep(undefined, 'item'), null)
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
