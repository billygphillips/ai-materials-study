import { useCallback, useState } from 'react'
import { api } from '../api.js'
import TokenPrompt from '../components/TokenPrompt.jsx'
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
