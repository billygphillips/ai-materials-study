import { S } from '../strings.js'

// Shown right after a practice answer: whether it was right and what the right answer was.
// The numbers come from the state the server returned; `options` (from the previous screen,
// when we still have it) only adds the option's words. Continue here changes nothing on the
// server: the next state has already arrived, this just waits until the participant has read it.
// Ends the sentence with one full stop, even if the option's own text already ends with one.
const sentence = (text) => (/[.!?]$/.test(text) ? text : `${text}.`)

export default function PracticeFeedback({ feedback, options, onContinue }) {
  const label = (id) => {
    const found = options?.find((o) => o.id === id)
    return found ? `${id}. ${found.text}` : `option ${id}`
  }
  return (
    <div className="pform">
      <h1 id="step-heading" tabIndex={-1} className="pheading">
        {feedback.was_correct ? S.feedbackCorrect : S.feedbackWrong}
      </h1>
      <section className={feedback.was_correct ? 'puzzle fb fb-right' : 'puzzle fb fb-wrong'}>
        <p>{sentence(S.feedbackYours(label(feedback.chosen_option)))}</p>
        {!feedback.was_correct && (
          <p>{sentence(S.feedbackRight(label(feedback.correct_option)))}</p>
        )}
        <p className="muted">{S.feedbackNote}</p>
      </section>
      <div className="pactions">
        <button className="pbtn" type="button" onClick={onContinue}>
          {S.continue}
        </button>
      </div>
    </div>
  )
}
