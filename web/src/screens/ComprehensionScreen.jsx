import { useState } from 'react'
import Actions from '../components/Actions.jsx'
import { PlainText } from '../plainText.js'
import { buildComprehensionPayload } from '../session/payloads.js'
import { S } from '../strings.js'

// The comprehension check. After a failed attempt the state says so (and, if the study allows,
// which questions were wrong; never the right answers). The screen is keyed by revision, so
// each attempt starts with nothing chosen.
export default function ComprehensionScreen({ state, submit }) {
  const questions = state.comprehension_questions ?? []
  const [answers, setAnswers] = useState({})
  const wrong = new Set(state.comprehension_wrong_question_ids ?? [])
  const complete = questions.length > 0 && questions.every((q) => answers[q.id])
  const left = state.comprehension_attempts_left

  function onSubmit(event) {
    event.preventDefault()
    if (!complete) return
    const fingerprint = questions.map((q) => `${q.id}=${answers[q.id]}`).join('&')
    submit.send(fingerprint, () => buildComprehensionPayload(answers))
  }

  return (
    <form className="pform" onSubmit={onSubmit} noValidate>
      <h1 id="step-heading" tabIndex={-1} className="pheading">
        {S.comprehensionHeading}
      </h1>
      {state.text && <PlainText text={state.text} />}
      {state.comprehension_failed && (
        <p className="notice" role="status">
          {S.attemptFailed}
        </p>
      )}
      {left != null && <p className="muted">{S.attemptsLeft(left)}</p>}
      {questions.map((q, index) => (
        <fieldset key={q.id} className={wrong.has(q.id) ? 'puzzle qcard qwrong' : 'puzzle qcard'}>
          <legend className="qlegend">
            <span className="muted">{S.question(index + 1)}</span>
            {wrong.has(q.id) && <span className="qflag"> {S.wrongMarked}</span>}
          </legend>
          <p className="qprompt">{q.prompt}</p>
          <div className="opts">
            {q.options.map((o) => (
              <label key={o.id} className="opt">
                <input
                  type="radio"
                  name={`q-${q.id}`}
                  value={o.id}
                  checked={answers[q.id] === o.id}
                  onChange={() => setAnswers((prev) => ({ ...prev, [q.id]: o.id }))}
                />
                <span className="optid">{o.id}</span>
                <span>{o.text}</span>
              </label>
            ))}
          </div>
        </fieldset>
      ))}
      <Actions canSubmit={complete} disabledHint={S.answerAll} submit={submit} />
    </form>
  )
}
