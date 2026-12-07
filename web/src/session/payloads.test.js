import assert from 'node:assert/strict'
import { test } from 'node:test'
import {
  buildAnswerPayload,
  buildComprehensionPayload,
  choosePayload,
  consentPayload,
  isLoggedKind,
  emptyPayload,
} from './payloads.js'

const EVENTS = [{ kind: 'paste', at: '2026-12-07T10:00:00.000Z' }]
const item = (extra = {}) => ({
  kind: 'item',
  scratch_pad: { enabled: true, record: true },
  honeypot_field: true,
  ...extra,
})

test('an item payload carries the option, scratch text, events and the honeypot', () => {
  const payload = buildAnswerPayload(item(), {
    option: 'B',
    scratch: 'my working',
    events: EVENTS,
    honeypot: '',
  })
  assert.deepEqual(payload, { option: 'B', events: EVENTS, scratch: 'my working', honeypot: '' })
})

test('a practice payload never carries the honeypot (the server refuses it)', () => {
  const payload = buildAnswerPayload(item({ kind: 'practice' }), {
    option: 'A',
    scratch: '',
    events: [],
    honeypot: 'x',
  })
  assert.deepEqual(payload, { option: 'A', events: [] })
})

test('no honeypot when the study does not use one, no scratch when it is not stored', () => {
  const payload = buildAnswerPayload(
    item({ honeypot_field: false, scratch_pad: { enabled: true, record: false } }),
    { option: 'C', scratch: 'private', events: [], honeypot: '' },
  )
  assert.deepEqual(payload, { option: 'C', events: [] })
})

test('other payload shapes', () => {
  assert.deepEqual(consentPayload(), { consent: true })
  assert.deepEqual(emptyPayload(), {})
  assert.deepEqual(buildComprehensionPayload({ q1: 'A' }), { answers: { q1: 'A' } })
})

test('a retry of the same answer reuses the failed payload exactly', () => {
  const first = { option: 'A', events: EVENTS }
  const pending = { revision: 4, fingerprint: 'A', payload: first }
  const fresh = () => ({ option: 'A', events: [...EVENTS, { kind: 'blur', at: 'later' }] })
  assert.equal(choosePayload(pending, 4, 'A', fresh), first)
})

test('a changed answer, a new revision or no earlier attempt builds a fresh payload', () => {
  const pending = { revision: 4, fingerprint: 'A', payload: { option: 'A' } }
  const fresh = () => ({ option: 'B' })
  assert.deepEqual(choosePayload(pending, 4, 'B', fresh), { option: 'B' })
  assert.deepEqual(choosePayload(pending, 5, 'A', fresh), { option: 'B' })
  assert.deepEqual(choosePayload(null, 4, 'A', fresh), { option: 'B' })
})

test('only the event kinds the study logs are collected', () => {
  assert.equal(isLoggedKind(['paste'], 'paste'), true)
  for (const kind of ['copy', 'blur', 'visibility'])
    assert.equal(isLoggedKind(['paste'], kind), false)
  assert.equal(isLoggedKind(null, 'paste'), false)
})
