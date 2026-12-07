import assert from 'node:assert/strict'
import { test } from 'node:test'
import { DEFAULT_ENTRY, isFramed, readLink, redirectHost, safeRedirect } from './link.js'

const ENTRY = { participant_param: 'PROLIFIC_PID', experiment_param: 'sid', study_key_param: 'k' }

test('readLink uses the names from the config and trims', () => {
  const link = readLink('?PROLIFIC_PID=%20abc%20&sid=S1&k=key9&participant_id=other', ENTRY, 'st')
  assert.deepEqual(link, { participantId: 'abc', experimentId: 'S1', studyKey: 'key9' })
})

test('a missing or blank id is an empty string; the experiment id falls back to the study', () => {
  assert.deepEqual(readLink('', DEFAULT_ENTRY, 'st'), {
    participantId: '',
    experimentId: 'st',
    studyKey: '',
  })
  assert.equal(readLink('?participant_id=%20%20', DEFAULT_ENTRY, 'st').participantId, '')
})

test('safeRedirect accepts https and http on localhost only', () => {
  assert.equal(
    safeRedirect('https://app.example.org/done?cc=1'),
    'https://app.example.org/done?cc=1',
  )
  assert.ok(safeRedirect('http://localhost:3000/x'))
  assert.ok(safeRedirect('http://127.0.0.1:8080/x'))
  assert.ok(safeRedirect('http://[::1]:8080/x'))
})

test('safeRedirect refuses everything else', () => {
  for (const bad of [
    'http://example.org/',
    'javascript:alert(1)',
    'data:text/html,hi',
    '//example.org/',
    '/relative',
    'https://user:pw@example.org/',
    'http://localhost.evil.test/',
    'https://example.org/done#frag',
    'https://example.org/done#',
    '',
    null,
    undefined,
    42,
  ]) {
    assert.equal(safeRedirect(bad), null, String(bad))
  }
})

test('redirectHost names the host, or null', () => {
  assert.equal(redirectHost('https://app.example.org/done'), 'app.example.org')
  assert.equal(redirectHost('http://example.org/'), null)
})

test('isFramed', () => {
  const top = {}
  top.self = top
  top.top = top
  assert.equal(isFramed(top), false)
  assert.equal(isFramed({ self: {}, top: {} }), true)
  const blocked = {
    get top() {
      throw new Error('blocked')
    },
    self: {},
  }
  assert.equal(isFramed(blocked), true)
})
