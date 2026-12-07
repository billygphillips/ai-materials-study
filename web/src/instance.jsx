import { createContext, useContext, useEffect, useState } from 'react'
import { api } from './api.js'

// What this copy of the app is: asked once from the API, shared with every screen.
// status: 'loading' | 'ready' | 'unavailable'. mode: 'demo' | 'live' | null.
// If the API cannot say (not reachable, or an older version), the mode stays null and the
// screens act as if it were live: showing less is the safe direction.
const InstanceContext = createContext({ status: 'loading', mode: null, version: null })

export function InstanceProvider({ children }) {
  const [instance, setInstance] = useState({ status: 'loading', mode: null, version: null })

  useEffect(() => {
    // Stops a late answer from updating state after the component went away.
    const controller = new AbortController()
    api
      .instance({ signal: controller.signal })
      .then((body) => {
        const mode = body?.mode === 'demo' || body?.mode === 'live' ? body.mode : null
        setInstance({
          status: mode ? 'ready' : 'unavailable',
          mode,
          version: body?.version ?? null,
        })
      })
      .catch((error) => {
        if (error.name === 'AbortError') return
        setInstance({ status: 'unavailable', mode: null, version: null })
      })
    return () => controller.abort()
  }, [])

  return <InstanceContext.Provider value={instance}>{children}</InstanceContext.Provider>
}

export function useInstance() {
  return useContext(InstanceContext)
}
