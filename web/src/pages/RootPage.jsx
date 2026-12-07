import { useCallback, useState } from 'react'
import { api, ApiError } from '../api.js'
import { useInstance } from '../instance.jsx'
import { S } from '../strings.js'
import StudiesPage from './StudiesPage.jsx'

// "/": decided by the API. A demo copy opens on the list of studies. A live copy, or a copy
// whose mode we could not learn, shows one neutral sentence to anyone without a study link;
// a researcher can open a small token prompt to see the list. The token stays in memory only.
export default function RootPage() {
  const { status, mode } = useInstance()
  const [authed, setAuthed] = useState(api.hasResearcherToken())
  const [notice, setNotice] = useState('')

  // A 401 means the token is missing or wrong: forget it and go back to the neutral page.
  const onUnauthorized = useCallback(() => {
    api.forgetResearcherToken()
    setAuthed(false)
    setNotice(S.tokenExpired)
  }, [])

  if (status === 'loading') {
    return (
      <main id="main" className="page" aria-busy="true">
        <p className="muted">{S.loading}</p>
      </main>
    )
  }
  if (mode === 'demo' || (mode === 'live' && authed)) {
    return <StudiesPage onUnauthorized={onUnauthorized} />
  }
  return (
    <main id="main" className="page page-narrow">
      <p>{S.liveNeutral}</p>
      {mode === 'live' && <TokenPrompt notice={notice} onAccepted={() => setAuthed(true)} />}
    </main>
  )
}

// Checks the token against GET /api/studies before accepting it.
function TokenPrompt({ notice, onAccepted }) {
  const [open, setOpen] = useState(Boolean(notice))
  const [token, setToken] = useState('')
  const [error, setError] = useState(notice)
  const [checking, setChecking] = useState(false)

  async function submit(event) {
    event.preventDefault()
    if (!token.trim()) {
      setError(S.tokenEmpty)
      return
    }
    setChecking(true)
    setError('')
    api.setResearcherToken(token)
    try {
      await api.studies()
      onAccepted()
    } catch (err) {
      api.forgetResearcherToken()
      setError(err instanceof ApiError && err.status === 401 ? S.tokenRejected : S.tokenError)
    } finally {
      setChecking(false)
    }
  }

  if (!open) {
    return (
      <p>
        <button type="button" className="linklike" onClick={() => setOpen(true)}>
          {S.researcherAccess}
        </button>
      </p>
    )
  }
  return (
    <form className="token-form" onSubmit={submit}>
      <h2>{S.researcherAccess}</h2>
      <p className="muted" id="token-help">
        {S.tokenHelp}
      </p>
      <label htmlFor="researcher-token">{S.tokenLabel}</label>
      <input
        id="researcher-token"
        type="password"
        autoComplete="off"
        value={token}
        onChange={(event) => setToken(event.target.value)}
        aria-describedby={error ? 'token-help token-error' : 'token-help'}
      />
      {error && (
        <p id="token-error" role="alert" className="error-text">
          {error}
        </p>
      )}
      <button className="btn btn-primary" type="submit" disabled={checking}>
        {checking ? S.tokenChecking : S.tokenSubmit}
      </button>
    </form>
  )
}
