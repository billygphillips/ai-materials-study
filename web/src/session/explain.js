import { E } from '../explainStrings.js'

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

// Steps that repeat: an earlier record of the same kind helps to compare, but only under its
// own label. Every other step shows nothing but its own record.
const REPEATING = ['practice', 'item']

// What the panel may show for the screen the participant is on.
//   current: the record of THIS step. A step's record exists only once it is submitted, so only
//            the practice-feedback screen (shown just after a practice submit) has one: the
//            latest record, if it is a practice record.
//   earlier: the latest record of an earlier step of the same kind (puzzles and practice only).
export function panelRecords(recorded, screenKind) {
  const list = Array.isArray(recorded) ? recorded : []
  const last = list.length ? list[list.length - 1] : null
  if (screenKind === 'practice_feedback') {
    return { current: last?.step_kind === 'practice' ? last : null, earlier: null }
  }
  if (!REPEATING.includes(screenKind)) return { current: null, earlier: null }
  const same = list.filter((record) => record?.step_kind === screenKind)
  return { current: null, earlier: same.length ? same[same.length - 1] : null }
}

// The record as text, with the stored field names, and only the fields above. An answered
// attention record carries step: "attention" (the API labels it; the participant never sees
// that outside explain mode).
// In a study with aid arms (`armsHidden`) the source is left out even if a record carried it:
// it would tell the participant which arm they are in.
export function describeRecord(record, { armsHidden = false } = {}) {
  const shown = {}
  for (const field of SHOWN_FIELDS) {
    if (field === 'step' && !record?.step) continue
    if (field === 'aid_source' && armsHidden) continue
    if (field in (record ?? {})) shown[field] = record[field]
  }
  return JSON.stringify(shown, null, 2)
}

// The closing note of the record box. Browser events are mentioned only when the study logs some.
export function notShownText(logEvents, screenKind) {
  const kinds = Array.isArray(logEvents) ? logEvents : []
  return (
    (screenKind === 'practice_feedback' ? E.notShownFeedback : E.notShown) +
    (kinds.length ? E.eventsNote(kinds) : '')
  )
}

// The empty-state sentence for a step that has no record yet. `scratchRecord` is the state's
// scratch_pad.record: whether the working typed in the scratch pad is stored with an answer.
export function emptyText(screenKind, scratchRecord = false) {
  const text = E.empty[screenKind]
  if (typeof text === 'function') return text(scratchRecord === true)
  return text ?? E.emptyDefault
}

// The design decisions to list for the screen shown. The server sends the list for the step it
// is on (`decisions`) and for every kind of step (`decisions_by_kind`); the local
// practice-feedback screen uses the practice list, because the server is already on the next
// step. Anything that is not a list of strings is dropped, so the panel only ever shows text.
export function decisionsFor(data, screenKind) {
  const kind = screenKind === 'practice_feedback' ? 'practice' : screenKind
  const byKind = data?.decisions_by_kind
  const list = byKind && Array.isArray(byKind[kind]) ? byKind[kind] : data?.decisions
  return Array.isArray(list) ? list.filter((x) => typeof x === 'string' && x !== '') : []
}
