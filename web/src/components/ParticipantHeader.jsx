import { E } from '../explainStrings.js'
import Tag from './Tag.jsx'

// The participant's header: the study's neutral title only. The Demo tag and the explain
// switch appear in demo mode only; in live mode there is nothing else. No app links.
// `mode` and `explainAllowed` come from the API's public state, never from the URL.
export default function ParticipantHeader({
  title,
  mode,
  explainAllowed = false,
  explainOn = false,
  onExplainChange,
}) {
  const demo = mode === 'demo'
  return (
    <header className="pbar">
      <p className="ptitle">{title}</p>
      {demo && <Tag demo>Demo</Tag>}
      <span className="pspacer" />
      {demo && explainAllowed && (
        <label className="pswitch">
          <input
            type="checkbox"
            role="switch"
            checked={explainOn}
            aria-controls={explainOn ? 'explain' : undefined}
            onChange={(event) => onExplainChange?.(event.target.checked)}
          />
          {E.switchLabel}
        </label>
      )}
    </header>
  )
}
