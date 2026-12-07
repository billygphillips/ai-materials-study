// Reading the study link, and deciding where a finished participant may be sent.
// Plain functions, no React, so they are easy to test.

const LOCAL_HOSTS = ['localhost', '127.0.0.1', '[::1]']

// The ids carried by the link, using the parameter names the study's config gives (from
// GET /api/studies/:id/entry). Ids are trimmed; a blank one counts as missing. If the link
// has no experiment id, the study id stands in for it.
export function readLink(search, entry, studyId) {
  const params = new URLSearchParams(search)
  const read = (name) => (params.get(name) ?? '').trim()
  return {
    participantId: read(entry.participant_param),
    experimentId: read(entry.experiment_param) || studyId,
    studyKey: read(entry.study_key_param),
  }
}

// The parameter names to use when the API cannot say (an older API, or a network failure).
export const DEFAULT_ENTRY = {
  participant_param: 'participant_id',
  experiment_param: 'experiment_id',
  study_key_param: 'study_key',
}

// The address to send the participant to, or null if it is not safe. The address always comes
// from the API (the study's config), never from the link; this is a second check in the
// browser, the same rule as the server's: https, or http for localhost; no user name, password
// or # fragment. A page that was handed any other address (a mistake, or a changed server) shows
// the code instead of navigating.
export function safeRedirect(url) {
  if (typeof url !== 'string') return null
  let parsed
  try {
    parsed = new URL(url)
  } catch {
    return null
  }
  const secure = parsed.protocol === 'https:'
  const local = parsed.protocol === 'http:' && LOCAL_HOSTS.includes(parsed.hostname)
  if (!secure && !local) return null
  if (parsed.username || parsed.password) return null
  if (parsed.hash || url.includes('#')) return null
  return parsed.href
}

// The host name to show ("app.prolific.com"), or null when the address is not safe.
export function redirectHost(url) {
  const safe = safeRedirect(url)
  return safe ? new URL(safe).host : null
}

// True when the page is inside another page (an iframe). Reading window.top can throw in
// some sandboxes, which also means "framed".
export function isFramed(win) {
  try {
    return win.self !== win.top
  } catch {
    return true
  }
}
