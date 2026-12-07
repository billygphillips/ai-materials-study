import { S } from '../strings.js'

// The bottom row of a step: a status line and the submit button. `submit` is the page's
// sending state: { sending, error }. The button is disabled while sending and until the step
// can be submitted; `disabledHint` says why in words (never colour alone).
export default function Actions({ label = S.continue, canSubmit = true, disabledHint, submit }) {
  const { sending, error } = submit
  let status = ''
  if (sending) status = S.sendingStatus
  else if (!canSubmit) status = disabledHint ?? ''
  return (
    <div className="pactions">
      <div className="statusbox">
        <p id="status" className="status" role="status">
          {status}
        </p>
        {error && !sending && (
          <p className="status error" role="alert">
            {error}
          </p>
        )}
      </div>
      <button
        className="pbtn"
        type="submit"
        disabled={!canSubmit || sending}
        aria-busy={sending || undefined}
        aria-describedby="status"
      >
        {sending ? S.sending : label}
      </button>
    </div>
  )
}
