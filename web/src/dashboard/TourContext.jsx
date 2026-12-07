import { createContext, useContext, useEffect, useRef } from 'react'
import { D } from './strings.js'
import { TOUR_LENGTH, TOUR_STEPS, canAdvance } from './tour.js'

// What the layout shares with the pages: the open step, the controls, and whether a dataset has
// been generated (an action step waits for it).
export const TourContext = createContext({ step: null })

export function useTour() {
  return useContext(TourContext)
}

// "tour-target" is the 2px accent outline on the element the open step is about.
export function useTargetClass(target) {
  const { step } = useTour()
  return step !== null && TOUR_STEPS[step].target === target ? 'tour-target' : ''
}

// The tour box. A page puts it right next to the element a step is about; it renders only for
// that step. It sits in the page flow (never over the element) and takes focus when it opens.
export function TourBox({ target }) {
  const tour = useTour()
  const heading = useRef(null)
  const active = tour.step !== null && TOUR_STEPS[tour.step].target === target
  const step = active ? TOUR_STEPS[tour.step] : null

  useEffect(() => {
    if (!active) return
    const node = heading.current
    node?.focus({ preventScroll: true })
    node?.closest('.tour')?.scrollIntoView({ block: 'nearest' })
  }, [active, tour.step])

  if (!step) return null
  const last = tour.step === TOUR_LENGTH - 1
  const nextAllowed = canAdvance(tour.step, tour.generated)
  return (
    <div className="tour" role="dialog" aria-modal="false" aria-labelledby="tour-heading">
      <p className="tour-step">{D.tourStep(tour.step + 1, TOUR_LENGTH)}</p>
      <h2 id="tour-heading" tabIndex={-1} ref={heading}>
        {step.title}
      </h2>
      <p>{step.body}</p>
      {step.action && !nextAllowed && <p className="tour-wait">{D.tourWait}</p>}
      <p className="tour-keys muted">{D.tourHint}</p>
      <div className="tour-actions">
        <button type="button" className="linklike" onClick={tour.end}>
          {D.tourEnd}
        </button>
        <span className="tour-buttons">
          <button type="button" className="btn" onClick={tour.back} disabled={tour.step === 0}>
            {D.tourBack}
          </button>
          <button
            type="button"
            className="btn btn-primary"
            onClick={tour.next}
            disabled={!nextAllowed}
          >
            {last ? D.tourFinish : D.tourNext}
          </button>
        </span>
      </div>
    </div>
  )
}
