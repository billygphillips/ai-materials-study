import { useState } from 'react'
import Actions from '../components/Actions.jsx'
import CompletionPanel from '../components/CompletionPanel.jsx'
import { PlainText, PromptText } from '../plainText.js'
import { buildTextPayload, consentPayload, emptyPayload, TEXT_MAX } from '../session/payloads.js'
import { S } from '../strings.js'

const HEADINGS = {
  consent: S.consentHeading,
  instructions: S.instructionsHeading,
  comprehension: S.comprehensionHeading,
  recall: S.recallHeading,
  feedback: S.feedbackHeading,
  final: S.finalHeading,
  complete: S.completeHeading,
  screened_out: S.screenedOutHeading,
}

function optionLabel(option) {
  return `${option.id}. ${option.text}`
}

// Screens that are mostly text: consent, instructions, aid, worked example, group feedback,
// the two free-text questions (recall, final) and the two ending screens. The button
// submits an empty payload (or the consent flag, or the typed text); the server decides
// what comes next.
export default function TextScreen({ state, submit, completion }) {
  const kind = state.kind
  const [text, setText] = useState('')
  const asksText = kind === 'recall' || kind === 'final'
  const ending = kind === 'complete' || kind === 'screened_out'
  const example = state.worked_example

  let heading = HEADINGS[kind]
  if (kind === 'aid') heading = state.aid_label || 'Aid'
  if (kind === 'example') heading = S.exampleHeading

  function onSubmit(event) {
    event.preventDefault()
    if (asksText) {
      submit.send(text, () => buildTextPayload(text))
    } else if (kind === 'consent') {
      submit.send('', consentPayload)
    } else {
      submit.send('', emptyPayload)
    }
  }

  return (
    <form className="pform" onSubmit={onSubmit} noValidate>
      <h1 id="step-heading" tabIndex={-1} className="pheading">
        {heading}
      </h1>
      {kind === 'aid' && (
        <div className="aidbox aidbox-page">
          <PlainText text={state.aid_text} />
        </div>
      )}
      {example && (
        <section className="puzzle" aria-label={S.exampleHeading}>
          <PromptText text={example.prompt} />
          <ul className="opts opts-static">
            {example.options.map((option) => (
              <li
                key={option.id}
                className={option.id === example.correct_option ? 'opt opt-right' : 'opt'}
              >
                <span className="optid">{option.id}</span>
                <span>{option.text}</span>
              </li>
            ))}
          </ul>
          <p className="exnote">
            {S.exampleCorrect(
              optionLabel(
                example.options.find((o) => o.id === example.correct_option) ?? {
                  id: example.correct_option,
                  text: '',
                },
              ),
            )}
          </p>
          <h2 className="subhead">{S.exampleSolution}</h2>
          <PlainText text={example.solution} />
        </section>
      )}
      {state.text && <PlainText text={state.text} />}
      {kind === 'complete' && <CompletionPanel completion={completion} />}
      {asksText && (
        <div className="scratch">
          <label htmlFor="free-text" className="visually-hidden">
            {heading}
          </label>
          <textarea
            id="free-text"
            rows={5}
            maxLength={TEXT_MAX}
            value={text}
            placeholder={S.textPlaceholder}
            onChange={(event) => setText(event.target.value)}
          />
          <p className="help">{S.textLimit(text.length, TEXT_MAX)}</p>
        </div>
      )}
      {!ending && (
        <Actions
          canSubmit={!asksText || text.trim().length > 0}
          disabledHint={S.writeAnswer}
          submit={submit}
        />
      )}
    </form>
  )
}
