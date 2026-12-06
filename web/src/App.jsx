import { useEffect, useState } from 'react'

// Set at build/dev time (see .env.example). Not a secret: it ends up in the bundle.
// A trailing slash is stripped because Render URLs may be pasted with one, which would
// make the request go to "//health".
const API_URL = import.meta.env.VITE_API_URL?.replace(/\/$/, '')

export default function App() {
  // One state object: { kind: 'loading' | 'ok' | 'error', ... }
  const [status, setStatus] = useState({ kind: 'loading' })

  useEffect(() => {
    // Stops a late response from updating state after the component went away.
    const controller = new AbortController()

    async function checkHealth() {
      if (!API_URL) {
        setStatus({ kind: 'error', message: 'VITE_API_URL is not set' })
        return
      }
      try {
        const response = await fetch(`${API_URL}/health`, { signal: controller.signal })
        if (!response.ok) {
          throw new Error(`API answered ${response.status}`)
        }
        const body = await response.json()
        // The API reports a full commit hash; show the short form.
        setStatus({ kind: 'ok', commit: String(body.git_commit).slice(0, 7) })
      } catch (error) {
        if (error.name === 'AbortError') return
        setStatus({ kind: 'error', message: error.message })
      }
    }

    checkHealth()
    return () => controller.abort()
  }, [])

  return (
    <main>
      <h1>TODO(Billy): text</h1>
      {status.kind === 'loading' && <p>API: checking...</p>}
      {status.kind === 'ok' && <p>API: ok (commit {status.commit})</p>}
      {status.kind === 'error' && <p className="error">API: error ({status.message})</p>}
    </main>
  )
}
