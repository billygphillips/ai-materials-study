// The guided tour's logic, without React: which step is on which page and element, when Next is
// allowed, and what a key press does. The tour is a box in the page (no dimmed backdrop).
import { D } from './strings.js'

// One entry per step in D.tourSteps. `page` is the dashboard section the step is on, `target`
// the element it is about (an id used by the pages), `action` marks a step that waits for the
// visitor to press Generate.
export const TOUR_STEPS = [
  { page: 'design', target: 'tour-sidebar', action: false },
  { page: 'design', target: 'tour-cells', action: false },
  { page: 'design', target: 'tour-balance', action: false },
  { page: 'results', target: 'tour-settings', action: true },
  { page: 'results', target: 'tour-effect', action: false },
  { page: 'results', target: 'tour-types', action: false },
  { page: 'results', target: 'tour-accuracy', action: false },
  { page: 'setup', target: 'tour-validation', action: false },
  { page: 'data', target: 'tour-data-types', action: false },
  { page: 'power', target: 'tour-power', action: false },
  { page: 'export', target: 'tour-export', action: false },
].map((step, i) => ({ ...step, ...D.tourSteps[i] }))

export const TOUR_LENGTH = TOUR_STEPS.length

// State: { step: number | null }. null means the tour is closed.
export const CLOSED = { step: null }

export function tourReducer(state, action) {
  switch (action.type) {
    case 'start': {
      const at = Number.isInteger(action.at) ? action.at : 0
      return { step: Math.min(Math.max(at, 0), TOUR_LENGTH - 1) }
    }
    case 'next':
      if (state.step === null) return state
      return state.step >= TOUR_LENGTH - 1 ? CLOSED : { step: state.step + 1 }
    case 'back':
      if (state.step === null) return state
      return { step: Math.max(state.step - 1, 0) }
    case 'end':
      return CLOSED
    default:
      return state
  }
}

// Next is blocked on an action step until the visitor has generated a dataset.
export function canAdvance(step, generated) {
  if (step === null) return false
  return !TOUR_STEPS[step].action || generated
}

// What a key does while the tour is open: 'next', 'back', 'end' or null. Arrow keys are left
// alone when the focus is in a form control (a slider uses them) or a modifier is held.
export function actionForKey(event, { step, generated }) {
  if (step === null || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return null
  if (event.key === 'Escape') return 'end'
  const tag = String(event.targetTag ?? '').toUpperCase()
  if (['INPUT', 'TEXTAREA', 'SELECT'].includes(tag) || event.targetEditable) return null
  if (event.key === 'ArrowRight') return canAdvance(step, generated) ? 'next' : null
  if (event.key === 'ArrowLeft') return step > 0 ? 'back' : null
  return null
}

// "?tour=4" in a link starts the tour at step 4 (1-based). Anything else means no request.
export function stepFromQuery(value) {
  if (!/^\d+$/.test(value ?? '')) return null
  const n = Number(value)
  return n >= 1 && n <= TOUR_LENGTH ? n - 1 : null
}
