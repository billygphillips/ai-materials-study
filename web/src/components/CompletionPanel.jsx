import { useEffect, useState } from 'react'
import { isFramed, redirectHost, safeRedirect } from '../session/link.js'
import { S } from '../strings.js'

export const REDIRECT_SECONDS = 5

// Shown on the last screen. `completion` comes from the API: the code, and in redirect mode
// the address to send the participant to (set in the study's config, never from the link).
//
// Redirect: the page waits a few seconds, so the participant sees the thank-you and the code,
// then navigates. Inside an iframe it does not navigate by itself (a browser may refuse to let
// a framed page move the whole window without a click); it shows a link that opens in the
// top window instead. An address that is not https (or http on localhost) is never followed.
export default function CompletionPanel({ completion }) {
  const [copyNote, setCopyNote] = useState('')
  const target = completion?.mode === 'redirect' ? safeRedirect(completion.redirect_url) : null
  const framed = isFramed(window)

  useEffect(() => {
    if (!target || framed) return undefined
    const timer = setTimeout(() => window.location.assign(target), REDIRECT_SECONDS * 1000)
    return () => clearTimeout(timer)
  }, [target, framed])

  if (!completion?.code) return null
  const host = target ? redirectHost(target) : null

  async function copy() {
    try {
      await navigator.clipboard.writeText(completion.code)
      setCopyNote(S.codeCopied)
    } catch {
      setCopyNote(S.copyFailed)
    }
  }

  return (
    <section className="completion" aria-labelledby="completion-label">
      <h2 id="completion-label" className="subhead">
        {S.completionLabel}
      </h2>
      <p className="ccode" data-testid="completion-code">
        {completion.code}
      </p>
      <p className="help">{S.completionHelp}</p>
      <div className="crow">
        <button type="button" className="pbtn pbtn-secondary" onClick={copy}>
          {S.copyCode}
        </button>
        <span role="status" className="help">
          {copyNote}
        </span>
      </div>
      {completion.mode === 'redirect' && !target && (
        <p className="notice" role="status">
          {S.redirectBlocked}
        </p>
      )}
      {host && (
        <div className="notice" role="status">
          <p>{framed ? S.redirectFramedNotice(host) : S.redirectNotice(host, REDIRECT_SECONDS)}</p>
          <a href={target} target="_top" rel="noreferrer" data-testid="redirect-link">
            {S.redirectLink(host)}
          </a>
        </div>
      )}
    </section>
  )
}
