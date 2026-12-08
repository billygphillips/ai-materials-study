// The API client: the one place that talks to the StudyRig API.
//
// Rules this file keeps:
// - The base URL comes from VITE_API_URL (set at build time, see .env.example).
// - The session token lives in memory and in sessionStorage (so a reload can resume). It is
//   only ever sent in the Authorization header: never in a URL, a log line or an error message.
// - Error bodies look like {"detail": ...}; they are turned into plain messages.
// - Submitting an answer can be retried safely: the retry sends the same revision and payload,
//   and the API answers a repeated submit with the same state (it is counted once).

import { sessionStore } from './storage.js'

const TOKEN_KEY_PREFIX = 'studyrig.token.'

// Status codes that mean "the server or the network in between had a hiccup".
// The API's stable code for a session frozen by an older version (api/routes_participant.py).
export const OLDER_VERSION_CODE = 'session_from_older_version'

const RETRYABLE_STATUSES = [502, 503, 504]

export class ApiError extends Error {
  constructor(message, { status = 0, network = false, code = null } = {}) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.network = network
    // A stable error code from the API (body field `code`), for logic that must not depend
    // on the wording of the message. Null when the API sent none.
    this.code = code
  }
}

// Wraps sessionStorage so a blocked or full store never breaks the app.
function safeStorage(storage) {
  return {
    get(key) {
      try {
        return storage?.getItem(key) ?? null
      } catch {
        return null
      }
    },
    set(key, value) {
      try {
        storage?.setItem(key, value)
      } catch {
        // Private windows can refuse storage; the token then lives in memory only.
      }
    },
    remove(key) {
      try {
        storage?.removeItem(key)
      } catch {
        // Nothing to do.
      }
    },
  }
}

// Turns an error response into one plain sentence for the screen.
export function messageFromResponse(status, body) {
  const detail = body?.detail
  if (typeof detail === 'string' && detail.trim()) return detail
  if (Array.isArray(detail)) {
    // FastAPI's own request validation sends a list of {loc, msg, type}.
    const messages = detail.map((item) => item?.msg).filter(Boolean)
    if (messages.length) return `Some of the input was not valid: ${messages.join('; ')}.`
  }
  if (status === 401) return 'This session was not found. Please start again.'
  if (status === 413) return 'That was too much text to send.'
  if (status === 429) return 'Too many attempts. Please wait a while and try again.'
  if (status >= 500) return 'The server had a problem. Please try again in a moment.'
  return `The request failed (status ${status}).`
}

export const NETWORK_MESSAGE = 'Could not reach the server. Check your connection and try again.'

const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms))

// Everything is injectable so the tests can use a fake fetch and storage.
export function createApiClient({
  baseUrl = import.meta.env?.VITE_API_URL,
  fetchFn = (...args) => globalThis.fetch(...args),
  storage = sessionStore(),
  retryDelaysMs = [500, 1500],
} = {}) {
  // A trailing slash is stripped because Render URLs may be pasted with one.
  const base = (baseUrl ?? '').replace(/\/$/, '')
  const store = safeStorage(storage)
  const memoryTokens = new Map()
  // The researcher token is kept in memory only: not in storage, not in a URL. A reload
  // forgets it, on purpose.
  let researcherToken = null

  function getToken(studyId) {
    return memoryTokens.get(studyId) ?? store.get(TOKEN_KEY_PREFIX + studyId)
  }
  function setToken(studyId, token) {
    memoryTokens.set(studyId, token)
    store.set(TOKEN_KEY_PREFIX + studyId, token)
  }
  function clearToken(studyId) {
    memoryTokens.delete(studyId)
    store.remove(TOKEN_KEY_PREFIX + studyId)
  }

  // One request, no retries. Returns the parsed JSON body or throws an ApiError.
  async function requestOnce(path, { method = 'GET', body, token, researcherToken, signal } = {}) {
    if (!base) throw new ApiError('The app is not connected to an API (VITE_API_URL is not set).')
    const headers = {}
    if (body !== undefined) headers['Content-Type'] = 'application/json'
    if (token) headers.Authorization = `Bearer ${token}`
    // The researcher token goes in a header, never in the URL.
    if (researcherToken) headers['X-Researcher-Token'] = researcherToken
    let response
    try {
      response = await fetchFn(`${base}${path}`, {
        method,
        headers,
        body: body === undefined ? undefined : JSON.stringify(body),
        signal,
      })
    } catch (error) {
      if (error?.name === 'AbortError') throw error
      throw new ApiError(NETWORK_MESSAGE, { network: true })
    }
    let parsed = null
    try {
      parsed = await response.json()
    } catch {
      // An empty or non-JSON body: fall back to a message from the status.
    }
    if (!response.ok) {
      throw new ApiError(messageFromResponse(response.status, parsed), {
        status: response.status,
        code: typeof parsed?.code === 'string' ? parsed.code : null,
      })
    }
    return parsed
  }

  // Retries only when the same request is safe to repeat and the failure looks temporary.
  async function requestWithRetry(path, options) {
    let attempt = 0
    for (;;) {
      try {
        return await requestOnce(path, options)
      } catch (error) {
        const temporary =
          error instanceof ApiError && (error.network || RETRYABLE_STATUSES.includes(error.status))
        if (!temporary || attempt >= retryDelaysMs.length) throw error
        await wait(retryDelaysMs[attempt])
        attempt += 1
      }
    }
  }

  // For a call that needs the session token. It is async, so a missing token is a rejected
  // promise (never a synchronous throw). A 401 means the stored token is dead; a 409 with the
  // code `session_from_older_version` can never be resumed. Either way the token is forgotten
  // so the participant can start again.
  async function withToken(studyId, call) {
    const token = getToken(studyId)
    if (!token) throw new ApiError('No session is open for this study. Please start again.')
    try {
      return await call(token)
    } catch (error) {
      if (
        error instanceof ApiError &&
        (error.status === 401 ||
          (error.status === 409 && error.code === OLDER_VERSION_CODE))
      ) {
        clearToken(studyId)
      }
      throw error
    }
  }

  return {
    hasToken: (studyId) => Boolean(getToken(studyId)),
    forgetSession: clearToken,

    // GET /health: used by the dev check on the root page.
    health: (options) => requestOnce('/health', options),

    // GET /api/about: { mode, version, ... }. The server decides whether this copy is a demo.
    about: (options) => requestOnce('/api/about', options),

    // The researcher token for GET /api/studies (live copies). Memory only.
    setResearcherToken(token) {
      researcherToken = typeof token === 'string' && token.trim() ? token.trim() : null
    },
    hasResearcherToken: () => researcherToken !== null,
    forgetResearcherToken() {
      researcherToken = null
    },

    // GET /api/studies: the studies on this copy, with session counts. Public on a demo copy;
    // a live copy answers 401 without the researcher token.
    studies: (options) => requestWithRetry('/api/studies', { ...options, researcherToken }),

    // GET /api/studies/:id/entry: the names of the link's parameters, from the study's config.
    entry: (studyId, options) =>
      requestWithRetry(`/api/studies/${encodeURIComponent(studyId)}/entry`, options),
    // The study dashboard (researcher token on live copies). The design is a plain read; a
    // simulation is real work on the server, so it is sent once and never retried by itself.
    studyDesign: (studyId, options) =>
      requestWithRetry(`/api/studies/${encodeURIComponent(studyId)}/design`, {
        ...options,
        researcherToken,
      }),
    studySetup: (studyId, options) =>
      requestWithRetry(`/api/studies/${encodeURIComponent(studyId)}/setup`, {
        ...options,
        researcherToken,
      }),
    studyData: (studyId, options) =>
      requestWithRetry(`/api/studies/${encodeURIComponent(studyId)}/data`, {
        ...options,
        researcherToken,
      }),
    // The export zip, as a Blob. The token goes in a header, so this is a fetch (not a link).
    async studyExport(studyId, { signal } = {}) {
      if (!base) throw new ApiError('The app is not connected to an API (VITE_API_URL is not set).')
      const headers = researcherToken ? { 'X-Researcher-Token': researcherToken } : {}
      let response
      try {
        response = await fetchFn(`${base}/api/studies/${encodeURIComponent(studyId)}/export`, {
          headers,
          signal,
        })
      } catch (error) {
        if (error?.name === 'AbortError') throw error
        throw new ApiError(NETWORK_MESSAGE, { network: true })
      }
      if (!response.ok) {
        let body = null
        try {
          body = await response.json()
        } catch {
          // Not JSON: the status gives the message.
        }
        throw new ApiError(messageFromResponse(response.status, body), { status: response.status })
      }
      const disposition = response.headers.get('content-disposition') ?? ''
      const name = /filename="([^"]+)"/.exec(disposition)?.[1] ?? `${studyId}_export.zip`
      return { blob: await response.blob(), name }
    },
    studyPower: (studyId, options) =>
      requestWithRetry(`/api/studies/${encodeURIComponent(studyId)}/power`, {
        ...options,
        researcherToken,
      }),
    // A small power curve run on the server: real work, so sent once and never retried.
    runPower: (studyId, params, options) =>
      requestOnce(`/api/studies/${encodeURIComponent(studyId)}/power`, {
        ...options,
        method: 'POST',
        body: params,
        researcherToken,
      }),
    simulate: (studyId, params, options) =>
      requestOnce(`/api/studies/${encodeURIComponent(studyId)}/simulation`, {
        ...options,
        method: 'POST',
        body: params,
        researcherToken,
      }),

    // Starting twice would create two sessions, so a start is never retried automatically.
    async startSession(studyId, { participantId, experimentId, studyKey, chosenCondition }) {
      const body = { participant_id: participantId, experiment_id: experimentId }
      if (studyKey) body.study_key = studyKey
      if (chosenCondition) body.chosen_condition = chosenCondition
      const result = await requestOnce(`/api/studies/${encodeURIComponent(studyId)}/sessions`, {
        method: 'POST',
        body,
      })
      const { token, ...session } = result ?? {}
      if (typeof token !== 'string' || !token) {
        throw new ApiError('The server did not return a session. Please try again.')
      }
      setToken(studyId, token)
      return session
    },

    // Resume after a reload.
    getSession: (studyId, options) =>
      withToken(studyId, (token) => requestWithRetry('/api/session', { ...options, token })),

    getExplain: (studyId, options) =>
      withToken(studyId, (token) =>
        requestWithRetry('/api/session/explain', { ...options, token }),
      ),

    // The caller passes the revision it saw. Every retry sends the same revision and payload.
    advance: (studyId, revision, payload, options) =>
      withToken(studyId, (token) =>
        requestWithRetry('/api/session/advance', {
          ...options,
          method: 'POST',
          body: { revision, payload },
          token,
        }),
      ),
  }
}

// The client the app uses.
export const api = createApiClient()
