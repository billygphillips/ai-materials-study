import { useState } from 'react'
import Actions from '../components/Actions.jsx'
import { PlainText, PromptText } from '../plainText.js'
import { buildAnswerPayload, SCRATCH_MAX } from '../session/payloads.js'
import { useBrowserEvents } from '../session/useBrowserEvents.js'
import { S } from '../strings.js'

// The strategy (aid) box is open on wide screens and closed on phones, where it would push the
// puzzle off the first screen. Read once when the screen opens.
function startsOpen() {
  try {
    return !window.matchMedia('(max-width: 600px)').matches
  } catch {
    return true
  }
}

// A practice puzzle or a scored item. They look the same on purpose (a practice page only
// adds its label), and the attention item is just another item: the state carries nothing
// that would tell it apart, so neither does this screen.
export default function PuzzleScreen({ state, submit }) {
  const { item, progress } = state
  const practice = state.kind === 'practice'
  const [option, setOption] = useState('')
  const [scratch, setScratch] = useState('')
  const [honeypot, setHoneypot] = useState('')
  const [aidOpen, setAidOpen] = useState(startsOpen)
  const events = useBrowserEvents(state.log_events)
  const pad = state.scratch_pad
  const heading = progress
    ? (practice ? S.practice : S.puzzle)(progress.current, progress.total)
    : practice
      ? 'Practice puzzle'
      : 'Puzzle'

  function onSubmit(event) {
    event.preventDefault()
    if (!option) return
    submit.send(`${option}\u0000${scratch}`, () =>
      buildAnswerPayload(state, { option, scratch, events: events.current, honeypot }),
    )
  }

  return (
    <form className="pform" onSubmit={onSubmit} noValidate>
      <div className="progress">
        <h1 id="step-heading" tabIndex={-1} className="pheading progress-title">
          {heading}
        </h1>
        {progress && (
          <div className="bar" aria-hidden="true">
            <div style={{ width: `${Math.round((progress.current / progress.total) * 100)}%` }} />
          </div>
        )}
        {practice && <p className="practice-tag">{S.practiceTag}</p>}
      </div>

      {item.aid_text && (
        <details
          className="aidbox"
          open={aidOpen}
          onToggle={(event) => setAidOpen(event.currentTarget.open)}
        >
          <summary>{item.aid_label || 'Aid'}</summary>
          <PlainText text={item.aid_text} />
        </details>
      )}

      <section className="puzzle" aria-label="Puzzle">
        <PromptText text={item.prompt} />
        <fieldset className="opts">
          <legend>{S.yourAnswer}</legend>
          {item.options.map((o) => (
            <label key={o.id} className="opt">
              <input
                type="radio"
                name="answer"
                value={o.id}
                checked={option === o.id}
                onChange={() => setOption(o.id)}
              />
              <span className="optid">{o.id}</span>
              <span>{o.text}</span>
            </label>
          ))}
        </fieldset>
      </section>

      {pad?.enabled && (
        <section className="scratch">
          <label htmlFor="scratch">
            {S.scratchLabel} <span className="muted">{S.scratchOptional}</span>
          </label>
          <textarea
            id="scratch"
            rows={4}
            maxLength={SCRATCH_MAX}
            value={scratch}
            onChange={(event) => setScratch(event.target.value)}
            aria-describedby="scratch-help"
          />
          <p id="scratch-help" className="help">
            {pad.record ? S.scratchRecorded : S.scratchNotRecorded}{' '}
            <span className="count">{S.scratchLimit(scratch.length, SCRATCH_MAX)}</span>
          </p>
        </section>
      )}

      {state.kind === 'item' && state.honeypot_field && (
        // Hidden from people: off screen, out of the tab order and ignored by screen readers.
        // A bot that fills in every field gives itself away.
        <div className="hp" aria-hidden="true">
          <label>
            {S.honeypotLabel}
            <input
              type="text"
              name="website_url"
              tabIndex={-1}
              autoComplete="off"
              value={honeypot}
              onChange={(event) => setHoneypot(event.target.value)}
            />
          </label>
        </div>
      )}

      <Actions
        label={S.submit}
        canSubmit={Boolean(option)}
        disabledHint={S.chooseAnswer}
        submit={submit}
      />
    </form>
  )
}
