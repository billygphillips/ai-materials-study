// The browser's sessionStorage, or null when even reading `window.sessionStorage` throws
// (storage blocked, some cross-site iframes). Callers treat null as "nothing is stored".
export function sessionStore() {
  try {
    return globalThis.sessionStorage ?? null
  } catch {
    return null
  }
}
