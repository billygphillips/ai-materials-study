// Pure helpers that build what the client sends to POST /api/session/advance.
// The server decides what happens next; the client only reports what the participant did.

// The server refuses scratch text longer than this (engine MAX_SCRATCH_CHARS) and recall or
// final answers longer than the text limit (MAX_TEXT_CHARS). Public state does not carry
// these numbers, so they are repeated here; the API's refusal is the real check.
export const SCRATCH_MAX = 5000
export const TEXT_MAX = 1000
export const MAX_EVENTS = 200

// The payload of a practice or item submit.
// - scratch is sent only when the study stores it (the server would drop it otherwise);
// - events are the ones the study records (state.log_events);
// - the honeypot goes on scored items only, and only when the study uses it (practice
//   payloads are refused if they carry the field).
export function buildAnswerPayload(state, { option, scratch, events, honeypot }) {
  const payload = { option, events: [...events] }
  if (state.scratch_pad?.record && scratch) payload.scratch = scratch
  if (state.kind === 'item' && state.honeypot_field) payload.honeypot = honeypot ?? ''
  return payload
}

export const buildComprehensionPayload = (answers) => ({ answers: { ...answers } })
export const buildTextPayload = (text) => ({ text })
export const emptyPayload = () => ({})
export const consentPayload = () => ({ consent: true })

// A failed submit is retried with exactly the payload that failed, as long as the participant
// has not changed their answer: the server recognises a repeated submit by its payload and
// counts it once. `pending` is the last attempt ({revision, fingerprint, payload}) or null.
// `fingerprint` is a string standing for what the participant typed or chose (not the events).
export function choosePayload(pending, revision, fingerprint, makeFresh) {
  if (pending && pending.revision === revision && pending.fingerprint === fingerprint) {
    return pending.payload
  }
  return makeFresh()
}

// Whether a browser event is collected: only the kinds the study logs (state.log_events).
export const isLoggedKind = (kinds, kind) => (kinds ?? []).includes(kind)
