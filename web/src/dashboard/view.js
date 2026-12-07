// Turns what the dashboard routes return into the words and numbers the pages show. Pure
// functions (no React) so they are easy to test. Everything returned is plain text.
import { D } from './strings.js'

const MINUS = '−'

// "+9.4" or "−3.6" (a real minus sign); one decimal by default.
export function signed(value, digits = 1) {
  if (value === null || value === undefined || Number.isNaN(value)) return '-'
  const text = Math.abs(value).toFixed(digits)
  if (Number(text) === 0) return (0).toFixed(digits)
  return `${value < 0 ? MINUS : '+'}${text}`
}

// "4.1 to 14.6" (no signs, minus signs only for negatives).
export function plainNumber(value, digits = 1) {
  if (value === null || value === undefined || Number.isNaN(value)) return '-'
  const text = Math.abs(value).toFixed(digits)
  return value < 0 && Number(text) !== 0 ? `${MINUS}${text}` : text
}

export function ciText(low, high) {
  if (low === null || low === undefined || high === null || high === undefined) return D.noInterval
  return `${plainNumber(low)} to ${plainNumber(high)}`
}

export const contains = (low, high, value) =>
  low !== null &&
  high !== null &&
  low !== undefined &&
  high !== undefined &&
  low <= value &&
  value <= high

// The rows of the recovered-effect table for one participant type.
export function effectRows(response, type = 'simulated') {
  const rows = (response?.estimates ?? []).filter((r) => r.participant_type === type)
  const pick = (exclusions) => rows.find((r) => r.exclusions === exclusions) ?? null
  return { withRow: pick('with'), withoutRow: pick('without') }
}

export function effectCaption(response) {
  const { withRow } = effectRows(response)
  const truth = signed(response.true_effect_pp)
  if (!withRow || withRow.ci_low_pp === null) return D.effectCaptionNone
  const est = signed(withRow.estimate_pp)
  const ci = ciText(withRow.ci_low_pp, withRow.ci_high_pp)
  return contains(withRow.ci_low_pp, withRow.ci_high_pp, response.true_effect_pp)
    ? D.effectCaptionCovers(truth, est, ci)
    : D.effectCaptionMisses(truth, est, ci)
}

// Groups the accuracy rows by task type, in the order the API sent them.
export function accuracyByTask(response, type = 'simulated') {
  const groups = []
  for (const row of response?.accuracy ?? []) {
    if (row.participant_type !== type) continue
    let group = groups.find((g) => g.task === row.task_type)
    if (!group) groups.push((group = { task: row.task_type, aided: null, unaided: null }))
    group[row.aided ? 'aided' : 'unaided'] = row
  }
  return groups
}

export function accuracyCaption(response) {
  const groups = accuracyByTask(response).filter((g) => g.aided && g.unaided)
  if (groups.length === 0) return ''
  const aidedLabel = groups[0].aided.condition
  const higher = groups.filter((g) => g.aided.accuracy_pp > g.unaided.accuracy_pp).length
  const overlap = groups
    .filter(
      (g) =>
        g.aided.ci_low_pp !== null &&
        g.unaided.ci_high_pp !== null &&
        g.aided.ci_low_pp <= g.unaided.ci_high_pp &&
        g.unaided.ci_low_pp <= g.aided.ci_high_pp,
    )
    .map((g) => g.task)
  let text = D.accuracyCaption(higher, groups.length, aidedLabel)
  if (overlap.length) text += D.accuracyOverlap(overlap.join(', '))
  return text
}

// The provenance line as parts, so the page can put the identifiers in monospace.
export function provenanceParts(p) {
  return {
    data: p.data === 'demo' ? D.provDemo : D.provSimulated,
    sample: D.provSample(p.n, p.seed),
    studyId: p.study_id,
    version: `v${p.version}`,
    hash: p.config_hash.slice(0, 6),
    aids: p.aid_source,
  }
}

export function provenanceText(p) {
  const x = provenanceParts(p)
  return [
    x.data,
    x.sample,
    `${x.studyId} ${x.version}`,
    x.hash,
    `${D.provAids} ${x.aids}`,
    D.provAbout,
  ].join(' · ')
}

export function typeName(type) {
  return D.typeNames[type] ?? type
}

// One plain sentence on whether the engine's cells are balanced, from the balance report.
export function balanceSentence(balance) {
  const tasks = Object.values(balance.per_task ?? {})
  if (tasks.length > 0) {
    const even = tasks.every(
      (t) => t.aided_cells === t.unaided_cells && new Set(t.position_counts).size === 1,
    )
    return even && (balance.first_block_aided_share ?? 0.5) === 0.5 ? D.balanced : D.notBalanced
  }
  const counts = Object.values(balance.per_condition ?? {})
  return counts.length > 0 && new Set(counts).size === 1 ? D.balancedBetween : D.notBalancedBetween
}
