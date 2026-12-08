// Run with `npm test` (Node's built-in test runner; no extra dependency).
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { ApiError, createApiClient, messageFromResponse, NETWORK_MESSAGE } from './api.js'

function fakeStorage() {
  const data = new Map()
  return {
    getItem: (key) => data.get(key) ?? null,
    setItem: (key, value) => data.set(key, value),
    removeItem: (key) => data.delete(key),
    data,
  }
}

function jsonResponse(status, body) {
  return { ok: status >= 200 && status < 300, status, json: async () => body }
}

// A fake fetch that answers from a list, in order, and records every call.
function scripted(answers) {
  const calls = []
  const fetchFn = async (url, init) => {
    calls.push({ url, init })
    const next = answers.shift()
    if (next instanceof Error) throw next
    return next
  }
  return { fetchFn, calls }
}

const base = 'https://api.example.test/'

test('messages come from the detail field', () => {
  assert.equal(messageFromResponse(409, { detail: 'study is full' }), 'study is full')
  assert.match(messageFromResponse(422, { detail: [{ msg: 'bad value' }] }), /bad value/)
  assert.match(messageFromResponse(500, null), /server had a problem/)
})

test('start stores the token and never puts it in a URL', async () => {
  const storage = fakeStorage()
  const { fetchFn, calls } = scripted([
    jsonResponse(200, { token: 'secret-token', revision: 0, state: { kind: 'consent' } }),
  ])
  const client = createApiClient({ baseUrl: base, fetchFn, storage })
  const session = await client.startSession('demo', { participantId: 'p1', experimentId: 'e1' })
  assert.equal(session.token, undefined)
  assert.equal(calls[0].url, 'https://api.example.test/api/studies/demo/sessions')
  assert.equal(storage.getItem('studyrig.token.demo'), 'secret-token')
  assert.ok(client.hasToken('demo'))
})

test('the token goes only in the Authorization header', async () => {
  const storage = fakeStorage()
  storage.setItem('studyrig.token.demo', 'secret-token')
  const { fetchFn, calls } = scripted([jsonResponse(200, { revision: 3, state: {} })])
  const client = createApiClient({ baseUrl: base, fetchFn, storage })
  await client.getSession('demo')
  assert.equal(calls[0].init.headers.Authorization, 'Bearer secret-token')
  assert.ok(!calls[0].url.includes('secret-token'))
})

test('a retried submit sends the same revision and payload', async () => {
  const storage = fakeStorage()
  storage.setItem('studyrig.token.demo', 't')
  const { fetchFn, calls } = scripted([
    new TypeError('network down'),
    jsonResponse(503, { detail: 'busy' }),
    jsonResponse(200, { revision: 5, state: {} }),
  ])
  const client = createApiClient({ baseUrl: base, fetchFn, storage, retryDelaysMs: [0, 0] })
  const result = await client.advance('demo', 4, { choice: 'b' })
  assert.equal(result.revision, 5)
  assert.equal(calls.length, 3)
  const bodies = new Set(calls.map((call) => call.init.body))
  assert.equal(bodies.size, 1)
  assert.deepEqual(JSON.parse([...bodies][0]), { revision: 4, payload: { choice: 'b' } })
})

test('a 409 is shown, not retried', async () => {
  const storage = fakeStorage()
  storage.setItem('studyrig.token.demo', 't')
  const { fetchFn, calls } = scripted([jsonResponse(409, { detail: 'stale revision' })])
  const client = createApiClient({ baseUrl: base, fetchFn, storage, retryDelaysMs: [0] })
  await assert.rejects(client.advance('demo', 1, {}), (error) => {
    assert.ok(error instanceof ApiError)
    assert.equal(error.message, 'stale revision')
    assert.equal(error.status, 409)
    return true
  })
  assert.equal(calls.length, 1)
})

test('giving up after the retries says the server could not be reached', async () => {
  const storage = fakeStorage()
  storage.setItem('studyrig.token.demo', 't')
  const { fetchFn } = scripted([new TypeError('x'), new TypeError('x')])
  const client = createApiClient({ baseUrl: base, fetchFn, storage, retryDelaysMs: [0] })
  await assert.rejects(client.advance('demo', 1, {}), { message: NETWORK_MESSAGE })
})

test('a 401 forgets the stored token', async () => {
  const storage = fakeStorage()
  storage.setItem('studyrig.token.demo', 'old')
  const { fetchFn } = scripted([jsonResponse(401, { detail: 'missing or invalid session token' })])
  const client = createApiClient({ baseUrl: base, fetchFn, storage })
  await assert.rejects(client.getSession('demo'))
  assert.equal(client.hasToken('demo'), false)
  assert.equal(storage.getItem('studyrig.token.demo'), null)
})

test('a start is never retried', async () => {
  const { fetchFn, calls } = scripted([new TypeError('x'), jsonResponse(200, { token: 't' })])
  const client = createApiClient({ baseUrl: base, fetchFn, storage: fakeStorage() })
  await assert.rejects(client.startSession('demo', { participantId: 'p', experimentId: 'e' }))
  assert.equal(calls.length, 1)
})

test('storage that throws does not break the client', async () => {
  const broken = {
    getItem: () => {
      throw new Error('blocked')
    },
    setItem: () => {
      throw new Error('blocked')
    },
    removeItem: () => {},
  }
  const { fetchFn } = scripted([jsonResponse(200, { token: 't', revision: 0, state: {} })])
  const client = createApiClient({ baseUrl: base, fetchFn, storage: broken })
  await client.startSession('demo', { participantId: 'p', experimentId: 'e' })
  assert.ok(client.hasToken('demo'))
})

test('about asks /api/about without a token', async () => {
  const { fetchFn, calls } = scripted([jsonResponse(200, { mode: 'demo', version: '0.1.0' })])
  const client = createApiClient({ baseUrl: base, fetchFn, storage: fakeStorage() })
  const about = await client.about()
  assert.equal(about.mode, 'demo')
  assert.equal(calls[0].url, 'https://api.example.test/api/about')
  assert.equal(calls[0].init.headers.Authorization, undefined)
})

test('calls without a stored token reject instead of throwing', async () => {
  const { fetchFn, calls } = scripted([])
  const client = createApiClient({ baseUrl: base, fetchFn, storage: fakeStorage() })
  for (const call of [
    () => client.getSession('demo'),
    () => client.getExplain('demo'),
    () => client.advance('demo', 1, {}),
  ]) {
    let promise
    assert.doesNotThrow(() => {
      promise = call()
    })
    await assert.rejects(promise, /start again/)
  }
  assert.equal(calls.length, 0)
})

test('a start response without a token stores nothing', async () => {
  const storage = fakeStorage()
  const { fetchFn } = scripted([jsonResponse(200, { revision: 0, state: {} })])
  const client = createApiClient({ baseUrl: base, fetchFn, storage })
  await assert.rejects(client.startSession('demo', { participantId: 'p', experimentId: 'e' }))
  assert.equal(client.hasToken('demo'), false)
  assert.equal(storage.data.size, 0)
})

test('a 409 about an older version forgets the token; other 409s keep it', async () => {
  const storage = fakeStorage()
  storage.setItem('studyrig.token.demo', 't')
  const { fetchFn } = scripted([
    jsonResponse(409, { detail: 'stale revision' }),
    jsonResponse(409, {
      detail: 'this session was created by an older version; please start a new session',
      code: 'session_from_older_version',
    }),
    // The same wording without the code is not enough: the client goes by the code.
    jsonResponse(409, { detail: 'this session was created by an older version' }),
  ])
  const client = createApiClient({ baseUrl: base, fetchFn, storage, retryDelaysMs: [] })
  await assert.rejects(client.advance('demo', 1, {}))
  assert.ok(client.hasToken('demo'))
  await assert.rejects(client.getSession('demo'), /older version/)
  assert.equal(client.hasToken('demo'), false)
  assert.equal(storage.getItem('studyrig.token.demo'), null)
  storage.setItem('studyrig.token.demo', 't')
  await assert.rejects(client.getSession('demo'), /older version/)
  assert.equal(client.hasToken('demo'), true)
})

test('the researcher token goes in a header, only when set, and can be forgotten', async () => {
  const { fetchFn, calls } = scripted([
    jsonResponse(200, { studies: [] }),
    jsonResponse(200, { studies: [] }),
    jsonResponse(401, { detail: 'A researcher token is needed.' }),
  ])
  const storage = fakeStorage()
  const api = createApiClient({ baseUrl: base, fetchFn, storage, retryDelaysMs: [] })
  assert.equal(api.hasResearcherToken(), false)
  await api.studies()
  assert.equal(calls[0].init.headers['X-Researcher-Token'], undefined)

  api.setResearcherToken('  secret  ')
  assert.equal(api.hasResearcherToken(), true)
  await api.studies()
  assert.equal(calls[1].init.headers['X-Researcher-Token'], 'secret')
  // Never in the URL, never in storage.
  assert.ok(!calls[1].url.includes('secret'))
  assert.equal(storage.data.size, 0)

  api.forgetResearcherToken()
  assert.equal(api.hasResearcherToken(), false)
  api.setResearcherToken('   ')
  assert.equal(api.hasResearcherToken(), false)
  await assert.rejects(api.studies(), (error) => error.status === 401)
})
