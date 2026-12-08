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

// ---- Aid arms

// The arm's name as words (the server's short_label): distinct, because arm names are unique.
export const shortArm = (name) => String(name).replace(/_/g, ' ')

// "ai strategy vs no aid"
export const comparisonName = (row) => `${shortArm(row.arm_a)} vs ${shortArm(row.arm_b)}`

export const armDecision = (row) => (row.significant ? D.decisionSignificant : D.decisionNot)

// The planned comparisons of one participant type, with or without exclusions, in the order
// the server sent them (each arm against no aid, then the declared contrasts).
export function armComparisons(response, type = 'simulated', exclusions = 'with') {
  return (response?.arms?.comparisons ?? []).filter(
    (r) => r.participant_type === type && r.exclusions === exclusions,
  )
}

export function armAccuracy(response, type = 'simulated') {
  return (response?.arms?.accuracy ?? []).filter((r) => r.participant_type === type)
}

export function armsEffectCaption(response) {
  const rows = armComparisons(response)
  return D.armsEffectCaption(rows.length, rows.filter((r) => r.significant).length)
}

export function armsAccuracyCaption(response) {
  const rows = armAccuracy(response)
  if (rows.length === 0) return ''
  const best = rows.reduce((a, b) => (b.accuracy_pp > a.accuracy_pp ? b : a))
  return D.armsAccuracyCaption(plainNumber(best.accuracy_pp), best.short_label)
}

// One plain sentence on whether the arm counts in the balance report are even. `balance` is
// the engine's report; a within design has per_task_arm and per_position_arm, a between design
// has per_condition (one cell per arm).
export function armBalanceSentence(balance) {
  const tables = [balance?.per_task_arm, balance?.per_position_arm].filter(
    (t) => t && Object.keys(t).length > 0,
  )
  if (tables.length > 0) {
    const counts = tables.flatMap((t) => Object.values(t).flatMap((row) => Object.values(row)))
    return new Set(counts).size === 1 ? D.armBalanced : D.armNotBalanced
  }
  const per = Object.values(balance?.per_condition ?? {})
  return per.length > 0 && new Set(per).size === 1 ? D.armBalancedBetween : D.armNotBalancedBetween
}

// "truth_chain: ai_strategy; swap_tracking: no_aid": the arm of each block, in block order.
export const armByTaskText = (cell) =>
  Object.entries(cell.arm_by_task ?? {})
    .map(([task, arm]) => `${task}: ${arm}`)
    .join('; ')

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

// ---- Power

export const pct = (share, digits = 1) => (share * 100).toFixed(digits)

// "81.7% (80.1% to 83.2%)"
export function powerText(point) {
  return `${pct(point.power)}% (${pct(point.ci_low)}% to ${pct(point.ci_high)}%)`
}

// The series the sentence and the planned-n marker are about: the smallest declared contrast
// when there is one, else the first.
export function mainSeries(power) {
  return power?.series?.find((s) => s.smallest) ?? power?.series?.[0] ?? null
}

// The 95% Monte Carlo margin, in points, for a share near `share` from `reps` runs.
export function mcMargin(reps, share = 0.8) {
  return (1.96 * Math.sqrt((share * (1 - share)) / reps) * 100).toFixed(1)
}

// The sentences under the chart, in order. Each is plain text. A rough check run on the
// server (source "on_demand") never gets a sentence that reads like a sample size.
export function powerSentences(power) {
  const main = mainSeries(power)
  if (!main) return []
  const target = Math.round(power.target * 100)
  const rough = power.source === 'on_demand'
  const out = []
  const at = main.at_planned
  if (at) {
    out.push(
      D.powerAtPlanned(
        main.name,
        power.planned_n,
        pct(at.power),
        pct(at.ci_low),
        pct(at.ci_high),
        at.reps,
      ),
    )
    if (!rough) {
      if (at.power < power.target) out.push(D.powerBelowTarget(target))
      else if (at.ci_low < power.target) out.push(D.powerIntervalLow(target, pct(at.ci_low)))
    }
  } else {
    out.push(D.powerPlannedOffGrid(power.planned_n))
  }
  if (!rough) out.push(targetSentence(main, target))
  const reps = main.points[0]?.reps ?? 0
  out.push(D.powerMonteCarlo(reps, mcMargin(reps, power.target)))
  if (reps < 100) out.push(D.powerFewRuns(reps))
  if (rough) out.push(D.powerOnDemandNote)
  return out
}

// True when the smallest n reaching the target is the first point: the curve does not say
// how much lower n could go.
export const reachesAtFirstPoint = (series) =>
  series.n_for_target !== null && series.n_for_target === series.points[0]?.n

export function targetSentence(series, target) {
  if (series.n_for_target === null) return D.powerNeverTarget(target)
  return reachesAtFirstPoint(series)
    ? D.powerNeedsTargetFirst(series.n_for_target, target)
    : D.powerNeedsTarget(series.n_for_target, target)
}

// "234 or fewer" when the first point already reaches the target.
export const needsText = (series) =>
  series.n_for_target === null
    ? D.neverReaches
    : reachesAtFirstPoint(series)
      ? D.orFewer(series.n_for_target)
      : String(series.n_for_target)

// A short text alternative for the chart: each line from its first to its last n, and its
// power at the planned n when it has one (the numbers are also in the table).
export function powerAlt(power) {
  const rows = power.series.map((s) => {
    const first = s.points[0]
    const last = s.points[s.points.length - 1]
    const at = s.at_planned ? `, ${pct(s.at_planned.power, 0)}% at the planned n` : ''
    return D.powerChartAltRow(
      s.name,
      `${pct(first.power, 0)}% at n ${first.n} to ${pct(last.power, 0)}% at n ${last.n}${at}`,
    )
  })
  return D.powerChartAlt(rows.join('; '), power.planned_n, Math.round(power.target * 100))
}

// Assumptions as [label, text] rows; the page shows them in a table.
export function assumptionRows(a, power) {
  if (!a) return []
  const rows = []
  if (a.arm_effects_pp) {
    const pairs = Object.entries(a.arm_effects_pp)
      .map(([name, v]) => `${name} ${signed(v, 0)}`)
      .join(', ')
    rows.push([D.rowArmEffects, `${D.armEffectsLine(pairs)} ${D.pointsWord}`])
  } else if (a.effect_pp !== null) {
    rows.push([D.rowEffect, `${signed(a.effect_pp, 0)} ${D.pointsWord}`])
  }
  rows.push(
    [D.rowBaseline, a.baseline],
    [D.rowPersonSd, `${a.person_sd_pp} ${D.pointsWord}`],
    [
      D.rowProblem,
      D.problemLine(
        pct(a.inattentive, 0),
        pct(a.too_fast, 0),
        pct(a.quitting, 0),
        pct(a.undeclared_bot, 0),
      ),
    ],
    [D.rowReps, String(a.reps)],
    [D.rowResamples, String(a.n_boot)],
    [
      D.rowSeed,
      a.seeds.length > 1
        ? D.seedsLine(a.seeds[0], a.seeds[a.seeds.length - 1], a.runs_per_seed)
        : String(a.seeds[0]),
    ],
    [D.rowPlannedN, String(power.planned_n)],
    [D.rowRule, power.rule],
  )
  return rows
}

// Validates the on-demand form. Returns { body } or { errors }. `arms` is the list of arm names.
export function powerRequest(form, limits) {
  const errors = {}
  const effect = Number(form.effect)
  if (form.effect === '' || !Number.isFinite(effect) || effect < -30 || effect > 30) {
    errors.effect = D.powerEffectInvalid
  }
  const armEffects = {}
  for (const name of limits.arms) {
    const v = Number(form.arms?.[name])
    if (
      form.arms?.[name] === undefined ||
      form.arms[name] === '' ||
      !Number.isFinite(v) ||
      v < -30 ||
      v > 30
    ) {
      errors[`arm:${name}`] = D.powerEffectInvalid
    } else armEffects[name] = v
  }
  const parts = form.ns.split(',').map((x) => x.trim())
  const ns = parts.map(Number)
  if (
    parts.some((x) => !/^\d+$/.test(x)) ||
    ns.length > limits.max_points ||
    ns.some((n) => n < limits.min_n || n > limits.max_n)
  ) {
    errors.ns = D.powerNsInvalid(limits.min_n, limits.max_n, limits.max_points)
  }
  const reps = Number(form.reps)
  if (!/^\d+$/.test(form.reps) || reps < 1 || reps > limits.max_reps) {
    errors.reps = D.powerRepsInvalid(limits.max_reps)
  }
  if (!/^\d+$/.test(form.seed) || Number(form.seed) > 2 ** 31 - 1) errors.seed = D.powerSeedInvalid
  if (Object.keys(errors).length) return { errors }
  const body = { ns, reps, seed: Number(form.seed) }
  if (limits.arms.length) body.arm_effects_pp = armEffects
  else body.effect_pp = effect
  return { body }
}
