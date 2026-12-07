import { useState } from 'react'
import { api, ApiError } from '../api.js'
import { S } from '../strings.js'

// Checks the token against GET /api/studies before accepting it.
export default function TokenPrompt({ notice, onAccepted }) {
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
