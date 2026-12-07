// Explain mode: what the panel shows from GET /api/session/explain. Pure functions, so they
// can be tested without a browser.
//
// The route returns every record of the session so far; the panel shows only the one that
// belongs to the step the participant is on. A step's own record only exists after it has
// been submitted, so on a step that is still open the panel shows the latest record of the
// same kind of step (for example the previous puzzle).

// The only fields the panel ever shows. Anything else a response might carry (an answer, a
// score) is dropped here, so it cannot reach the screen even if the server sent it by mistake.
const SHOWN_FIELDS = ['step_kind', 'step', 'task_type', 'aided', 'aid_source', 'response_ms']

// Explain mode may be offered only in a demo whose state says so. Live mode never has it,
// whatever else the state says.
export function explainAvailable(state) {
  return state?.mode === 'demo' && state?.explain_mode === true
}

// The latest record for this kind of step, or null.
export function recordForStep(recorded, stepKind) {
  if (!Array.isArray(recorded)) return null
  const matching = recorded.filter((record) => record?.step_kind === stepKind)
  return matching.length ? matching[matching.length - 1] : null
}

// The record as text, with the stored field names, and only the fields above. An answered
// attention record carries step: "attention" (the API labels it; the participant never sees
// that outside explain mode).
export function describeRecord(record) {
  const shown = {}
  for (const field of SHOWN_FIELDS) {
    if (field === 'step' && !record?.step) continue
    if (field in (record ?? {})) shown[field] = record[field]
  }
  return JSON.stringify(shown, null, 2)
}
