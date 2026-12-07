import { createContext, useContext, useEffect, useState } from 'react'
import { api } from './api.js'

// What this copy of the app is: asked once from the API, shared with every screen.
// status: 'loading' | 'ready' | 'unavailable'. mode: 'demo' | 'live' | null.
// If the API cannot say (not reachable, or an older version), the mode stays null and the
// screens act as if it were live: showing less is the safe direction.
const EMPTY = {
  status: 'loading',
  mode: null,
  version: null,
  dataPolicy: null,
  sourceUrl: null,
}
const InstanceContext = createContext(EMPTY)

export function InstanceProvider({ children }) {
  const [instance, setInstance] = useState(EMPTY)

  useEffect(() => {
    // Stops a late answer from updating state after the component went away.
    const controller = new AbortController()
    api
      .about({ signal: controller.signal })
      .then((body) => {
        const mode = body?.mode === 'demo' || body?.mode === 'live' ? body.mode : null
        setInstance({
          status: mode ? 'ready' : 'unavailable',
          mode,
          version: body?.version ?? null,
          dataPolicy: body?.data_policy ?? null,
          sourceUrl: body?.source_url ?? null,
        })
      })
      .catch((error) => {
        if (error.name === 'AbortError') return
        setInstance({ ...EMPTY, status: 'unavailable' })
      })
    return () => controller.abort()
  }, [])

  return <InstanceContext.Provider value={instance}>{children}</InstanceContext.Provider>
}

export function useInstance() {
  return useContext(InstanceContext)
}
