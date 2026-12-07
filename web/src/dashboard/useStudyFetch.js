import { useEffect, useState } from 'react'
import { ApiError } from '../api.js'

// Loads one dashboard read for a page: { status: 'loading' | 'ready' | 'error', data }. A 401
// (the researcher token went stale) is passed to the layout, which asks for the token again.
export default function useStudyFetch(load, onUnauthorized) {
  const [state, setState] = useState({ status: 'loading', data: null })
  useEffect(() => {
    const controller = new AbortController()
    setState({ status: 'loading', data: null })
    load({ signal: controller.signal })
      .then((data) => setState({ status: 'ready', data }))
      .catch((error) => {
        if (error.name === 'AbortError') return
        if (error instanceof ApiError && error.status === 401) onUnauthorized()
        else setState({ status: 'error', data: null })
      })
    return () => controller.abort()
  }, [load, onUnauthorized])
  return state
}
