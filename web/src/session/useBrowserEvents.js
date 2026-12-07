import { useEffect, useRef } from 'react'
import { isLoggedKind, MAX_EVENTS } from './payloads.js'

// Collects the browser events the study records (paste, copy, blur, visibility) while a
// practice or item screen is open. `kinds` comes from the public state (log_events): a kind the
// study does not record is never collected, so it is never sent. Returns a ref whose `current`
// is the list so far: [{kind, at}] with an ISO time that has a timezone.
export function useBrowserEvents(kinds) {
  const events = useRef([])
  const key = (kinds ?? []).join(',')
  useEffect(() => {
    const wanted = key ? key.split(',') : []
    if (wanted.length === 0) return undefined
    const add = (kind) => {
      if (isLoggedKind(wanted, kind) && events.current.length < MAX_EVENTS) {
        events.current.push({ kind, at: new Date().toISOString() })
      }
    }
    const onPaste = () => add('paste')
    const onCopy = () => add('copy')
    const onBlur = () => add('blur')
    const onVisibility = () => add('visibility')
    document.addEventListener('paste', onPaste)
    document.addEventListener('copy', onCopy)
    window.addEventListener('blur', onBlur)
    document.addEventListener('visibilitychange', onVisibility)
    return () => {
      document.removeEventListener('paste', onPaste)
      document.removeEventListener('copy', onCopy)
      window.removeEventListener('blur', onBlur)
      document.removeEventListener('visibilitychange', onVisibility)
    }
  }, [key])
  return events
}
