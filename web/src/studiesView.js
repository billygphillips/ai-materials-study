// Turns what GET /api/studies reports into the words the studies table shows. Pure functions
// (no React) so they are easy to test. Everything returned is plain text.
import { S } from './strings.js'

// "AI-written strategy vs No aid": the conditions, named after the aid's source (the API
// builds each label).
export function conditionsText(conditions) {
  return (conditions ?? []).map((c) => c.label).join(S.conditionsJoin)
}

// "ai strategy (AI), generic tip (generic), no aid": the arms of a study with aid arms.
export function armsText(arms) {
  const words = S.armSourceWords
  return (arms ?? [])
    .map((a) => (a.source === 'none' ? a.short_label : `${a.short_label} (${words[a.source]})`))
    .join(', ')
}

export function designText(design) {
  return design === 'between' ? S.designBetween : S.designWithin
}

// One line per participant type that has sessions, in a fixed order, for example
// ["200 simulated people", "20 LLM agent sessions"]. Empty when there are none.
export function sessionLines(sessions) {
  const lines = []
  for (const kind of ['human', 'human_demo', 'bot', 'simulated', 'llm_agent']) {
    const n = sessions?.[kind] ?? 0
    if (n > 0) {
      const [one, many] = S.sessionKinds[kind]
      lines.push(`${n.toLocaleString('en-US')} ${n === 1 ? one : many}`)
    }
  }
  return lines
}

// A link is only made from an http(s) address, so an odd value from the server is shown as
// nothing rather than becoming a javascript: link.
export function safeHttpUrl(value) {
  try {
    const url = new URL(value)
    return url.protocol === 'https:' || url.protocol === 'http:' ? url.href : null
  } catch {
    return null
  }
}
