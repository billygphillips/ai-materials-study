// Plotly specs for the two dashboard charts, following the style guide's chart template:
// system font, light gridlines, no legend (direct labels), a dashed line for the true value,
// no mode bar. Pure functions: they return {data, layout, config} and do not touch Plotly.
import { armDecision, ciText, comparisonName, plainNumber, signed } from './view.js'
import { D } from './strings.js'

export const COLORS = {
  aid: '#1565c0', // --accent
  noAid: '#8a929c',
  second: '#009e73', // Okabe-Ito bluish green, for the second series
  trueValue: '#b26b00', // --warning
  grid: '#eceef1',
  zero: '#8a929c',
  text: '#111418',
  textSecondary: '#4a4f55',
}
const SANS = 'Roboto, "Helvetica Neue", Arial, sans-serif'
const MONO = '"Roboto Mono", ui-monospace, Menlo, Consolas, monospace'

// Plotly draws a small HTML subset in labels; text from a config is shown as plain text.
export function plain(text) {
  return String(text).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
}

const baseLayout = (height) => ({
  height,
  autosize: true,
  paper_bgcolor: 'rgba(0,0,0,0)',
  plot_bgcolor: 'rgba(0,0,0,0)',
  font: { family: SANS, size: 13, color: COLORS.textSecondary },
  showlegend: false,
  hoverlabel: { font: { family: SANS, size: 13 }, bgcolor: '#fff', bordercolor: COLORS.noAid },
})

export const CONFIG = { displayModeBar: false, responsive: true, displaylogo: false }

const axis = (title) => ({
  title: { text: plain(title), font: { size: 14, color: COLORS.textSecondary }, standoff: 12 },
  gridcolor: COLORS.grid,
  gridwidth: 1,
  zeroline: false,
  showline: false,
  tickfont: { size: 13 },
  fixedrange: true,
})

// Recovered effect: one point and interval per analysis (with and without exclusions), the
// true effect as a dashed vertical line.
// Text next to a point, drawn outside the plot area if needed. It carries no marker.
function labelTrace(x, y, text, position) {
  return {
    type: 'scatter',
    mode: 'text',
    x: [x],
    y: [y],
    text: [`  ${plain(text)}  `],
    textposition: position,
    textfont: { size: 13, color: COLORS.text },
    cliponaxis: false,
    hoverinfo: 'skip',
    showlegend: false,
  }
}

export function effectChart({ withRow, withoutRow, trueEffect }) {
  const rows = [
    withRow && { row: withRow, name: D.withExclusions, color: COLORS.aid },
    withoutRow && { row: withoutRow, name: D.withoutExclusions, color: COLORS.second },
  ].filter((r) => r && r.row.estimate_pp !== null)
  const lows = rows.map((r) => r.row.ci_low_pp ?? r.row.estimate_pp)
  const highs = rows.map((r) => r.row.ci_high_pp ?? r.row.estimate_pp)
  const lo = Math.min(0, trueEffect, ...lows)
  const hi = Math.max(0, trueEffect, ...highs)
  const pad = Math.max((hi - lo) * 0.12, 2)
  const data = rows.map(({ row, name, color }, i) => ({
    type: 'scatter',
    mode: 'markers',
    name: plain(name),
    x: [row.estimate_pp],
    y: [rows.length - 1 - i],
    error_x: {
      type: 'data',
      symmetric: false,
      array: [(row.ci_high_pp ?? row.estimate_pp) - row.estimate_pp],
      arrayminus: [row.estimate_pp - (row.ci_low_pp ?? row.estimate_pp)],
      color,
      thickness: 2,
      width: 6,
    },
    marker: { color, size: 11 },
    customdata: [[ciText(row.ci_low_pp, row.ci_high_pp), row.n]],
    hovertemplate: `${plain(name)}<br>%{x:+.1f} points<br>95% CI %{customdata[0]}<br>n = %{customdata[1]}<extra></extra>`,
  }))
  // The values are written to the right of each interval (a label trace, no hover).
  rows.forEach(({ row }, i) => {
    data.push(
      labelTrace(
        row.ci_high_pp ?? row.estimate_pp,
        rows.length - 1 - i,
        `${signed(row.estimate_pp)} (${ciText(row.ci_low_pp, row.ci_high_pp)})`,
        'middle right',
      ),
    )
  })
  const layout = {
    ...baseLayout(230),
    margin: { l: 150, r: 150, t: 36, b: 56 },
    xaxis: { ...axis(D.effectAxis), range: [lo - pad, hi + pad * 2] },
    yaxis: {
      tickmode: 'array',
      tickvals: rows.map((_, i) => rows.length - 1 - i),
      ticktext: rows.map(({ row, name }) => `${plain(name)}<br>n = ${row.n}`),
      range: [-0.6, rows.length - 0.3],
      showgrid: false,
      zeroline: false,
      fixedrange: true,
      tickfont: { size: 13, color: COLORS.text },
    },
    shapes: [
      {
        type: 'line',
        xref: 'x',
        yref: 'paper',
        x0: 0,
        x1: 0,
        y0: 0,
        y1: 1,
        line: { color: COLORS.zero, width: 1 },
      },
      {
        type: 'line',
        xref: 'x',
        yref: 'paper',
        x0: trueEffect,
        x1: trueEffect,
        y0: 0,
        y1: 1,
        line: { color: COLORS.trueValue, width: 2, dash: 'dash' },
      },
    ],
    annotations: [
      {
        xref: 'x',
        yref: 'paper',
        x: trueEffect,
        y: 1,
        yanchor: 'bottom',
        xanchor: 'left',
        showarrow: false,
        text: `True ${signed(trueEffect)}`,
        font: { size: 13, color: COLORS.trueValue },
      },
    ],
  }
  return { data, layout, config: CONFIG }
}

// Accuracy by condition and task type: for each task type two rows (no aid, aid), each a point
// with its 95% CI and a direct label.
export function accuracyChart(groups) {
  const data = []
  const tickvals = []
  const ticktext = []
  let lo = 100
  let hi = 0
  groups.forEach((group, i) => {
    const base = i * 3
    tickvals.push(base + 0.5)
    ticktext.push(plain(group.task))
    for (const [row, color, offset] of [
      [group.unaided, COLORS.noAid, 0],
      [group.aided, COLORS.aid, 1],
    ]) {
      if (!row) continue
      lo = Math.min(lo, row.ci_low_pp ?? row.accuracy_pp)
      hi = Math.max(hi, row.ci_high_pp ?? row.accuracy_pp)
      data.push({
        type: 'scatter',
        mode: 'markers',
        name: plain(row.condition),
        x: [row.accuracy_pp],
        y: [base + offset],
        error_x: {
          type: 'data',
          symmetric: false,
          array: [(row.ci_high_pp ?? row.accuracy_pp) - row.accuracy_pp],
          arrayminus: [row.accuracy_pp - (row.ci_low_pp ?? row.accuracy_pp)],
          color,
          thickness: 2,
          width: 5,
        },
        marker: { color, size: 9 },
        customdata: [[ciText(row.ci_low_pp, row.ci_high_pp), row.n]],
        hovertemplate: `${plain(group.task)}, ${plain(row.condition)}<br>%{x:.1f}%<br>95% CI %{customdata[0]}<br>n = ${row.n}<extra></extra>`,
      })
      // No aid is named left of its interval, the aided condition right of its interval.
      data.push(
        offset === 0
          ? labelTrace(
              row.ci_low_pp ?? row.accuracy_pp,
              base + offset,
              row.condition,
              'middle left',
            )
          : labelTrace(
              row.ci_high_pp ?? row.accuracy_pp,
              base + offset,
              row.condition,
              'middle right',
            ),
      )
    }
  })
  const layout = {
    ...baseLayout(80 + groups.length * 72),
    margin: { l: 130, r: 150, t: 16, b: 56 },
    xaxis: {
      ...axis(D.accuracyAxis),
      range: [Math.max(Math.floor(lo / 5) * 5 - 15, 0), 100],
      ticksuffix: '',
    },
    yaxis: {
      tickmode: 'array',
      tickvals,
      ticktext,
      autorange: 'reversed',
      showgrid: false,
      zeroline: false,
      fixedrange: true,
      tickfont: { family: MONO, size: 13, color: COLORS.text },
    },
  }
  return { data, layout, config: CONFIG }
}

// Planned arm comparisons: one row each (first arm minus second) with its unadjusted 95% CI,
// a filled point when significant after Holm's correction and an open one when not (never colour
// alone), and a dashed diamond at the difference that was simulated. The labels are short and
// split over two lines so that they fit a phone.
export function armsEffectChart(rows) {
  const ys = rows.map((_, i) => rows.length - 1 - i)
  const lows = rows.map((r) => r.ci_low_pp ?? r.estimate_pp ?? 0)
  const highs = rows.map((r) => r.ci_high_pp ?? r.estimate_pp ?? 0)
  const truths = rows.map((r) => r.true_difference_pp ?? 0)
  const lo = Math.min(0, ...lows, ...truths)
  const hi = Math.max(0, ...highs, ...truths)
  const pad = Math.max((hi - lo) * 0.1, 2)
  const data = []
  rows.forEach((row, i) => {
    if (row.estimate_pp === null) return
    const color = row.significant ? COLORS.aid : COLORS.noAid
    data.push({
      type: 'scatter',
      mode: 'markers',
      name: plain(comparisonName(row)),
      x: [row.estimate_pp],
      y: [ys[i]],
      error_x: {
        type: 'data',
        symmetric: false,
        array: [(row.ci_high_pp ?? row.estimate_pp) - row.estimate_pp],
        arrayminus: [row.estimate_pp - (row.ci_low_pp ?? row.estimate_pp)],
        color,
        thickness: 2,
        width: 5,
      },
      marker: {
        color: row.significant ? color : '#ffffff',
        line: { color, width: 2 },
        size: 11,
      },
      customdata: [[ciText(row.ci_low_pp, row.ci_high_pp), armDecision(row)]],
      hovertemplate: `${plain(comparisonName(row))}<br>%{x:+.1f} points<br>95% CI %{customdata[0]} (unadjusted)<br>%{customdata[1]}<extra></extra>`,
    })
  })
  data.push({
    type: 'scatter',
    mode: 'markers',
    x: truths,
    y: ys,
    marker: { symbol: 'diamond-open', color: COLORS.trueValue, size: 12, line: { width: 2 } },
    hoverinfo: 'skip',
    showlegend: false,
  })
  const layout = {
    ...baseLayout(110 + rows.length * 58),
    margin: { l: 104, r: 16, t: 16, b: 64 },
    xaxis: { ...axis(D.armsChartAxis), range: [lo - pad, hi + pad] },
    yaxis: {
      tickmode: 'array',
      tickvals: ys,
      ticktext: rows.map(
        (r) => `${plain(shortWords(r.arm_a))}<br>vs ${plain(shortWords(r.arm_b))}`,
      ),
      range: [-0.6, rows.length - 0.4],
      showgrid: false,
      zeroline: false,
      fixedrange: true,
      tickfont: { size: 12, color: COLORS.text },
    },
    shapes: [
      {
        type: 'line',
        xref: 'x',
        yref: 'paper',
        x0: 0,
        x1: 0,
        y0: 0,
        y1: 1,
        line: { color: COLORS.zero, width: 1 },
      },
    ],
  }
  return { data, layout, config: CONFIG }
}

const shortWords = (name) => String(name).replace(/_/g, ' ')

export function armsEffectAlt(rows) {
  const parts = rows
    .map((r) =>
      D.armsChartAltRow(
        comparisonName(r),
        signed(r.estimate_pp),
        ciText(r.ci_low_pp, r.ci_high_pp),
        armDecision(r).toLowerCase(),
        signed(r.true_difference_pp),
      ),
    )
    .join('; ')
  return D.armsChartAlt(parts)
}

// Accuracy per arm: one point and 95% CI per arm, the arm's short label on the axis (no text
// to the sides of the points, so it fits a phone).
export function armsAccuracyChart(rows) {
  const ys = rows.map((_, i) => rows.length - 1 - i)
  const lows = rows.map((r) => r.ci_low_pp ?? r.accuracy_pp)
  const lo = Math.min(100, ...lows)
  const data = rows.map((row, i) => {
    const color = row.arm === 'no_aid' ? COLORS.noAid : COLORS.aid
    return {
      type: 'scatter',
      mode: 'markers',
      name: plain(row.short_label),
      x: [row.accuracy_pp],
      y: [ys[i]],
      error_x: {
        type: 'data',
        symmetric: false,
        array: [(row.ci_high_pp ?? row.accuracy_pp) - row.accuracy_pp],
        arrayminus: [row.accuracy_pp - (row.ci_low_pp ?? row.accuracy_pp)],
        color,
        thickness: 2,
        width: 5,
      },
      marker: { color, size: 10 },
      customdata: [[ciText(row.ci_low_pp, row.ci_high_pp), row.n]],
      hovertemplate: `${plain(row.short_label)}<br>%{x:.1f}%<br>95% CI %{customdata[0]}<br>n = %{customdata[1]}<extra></extra>`,
    }
  })
  const layout = {
    ...baseLayout(100 + rows.length * 54),
    margin: { l: 92, r: 16, t: 16, b: 64 },
    xaxis: {
      ...axis(D.armsAccuracyAxis),
      range: [Math.max(Math.floor(lo / 5) * 5 - 10, 0), 100],
    },
    yaxis: {
      tickmode: 'array',
      tickvals: ys,
      ticktext: rows.map((r) => plain(r.short_label)),
      range: [-0.6, rows.length - 0.4],
      showgrid: false,
      zeroline: false,
      fixedrange: true,
      tickfont: { size: 12, color: COLORS.text },
    },
  }
  return { data, layout, config: CONFIG }
}

export function armsAccuracyAlt(rows) {
  return D.armsAccuracyAlt(
    rows.map((r) => `${r.short_label} ${plainNumber(r.accuracy_pp)}%`).join(', '),
  )
}

// A short text alternative for the chart (the numbers are also in a table next to it).
export function effectAlt({ withRow, withoutRow, trueEffect }) {
  const part = (name, row) =>
    row
      ? `${name} ${signed(row.estimate_pp)} (95% CI ${ciText(row.ci_low_pp, row.ci_high_pp)})`
      : ''
  const rows = [part(D.withExclusions, withRow), part(D.withoutExclusions, withoutRow)]
    .filter(Boolean)
    .join('; ')
  return D.effectChartAlt(rows, signed(trueEffect))
}

export function accuracyAlt(groups) {
  const cell = (row) => (row ? `${row.condition} ${plainNumber(row.accuracy_pp)}%` : '')
  const rows = groups
    .map((g) => `${g.task}: ${[cell(g.unaided), cell(g.aided)].filter(Boolean).join(', ')}`)
    .join('; ')
  return D.accuracyChartAlt(rows)
}

// Power curve: one line per planned comparison, a shaded 95% band on the main one, a dashed
// line at the planned n and a faint one at the target power. Percent on the y axis.
export function powerChart({ series, plannedN, target }) {
  const main = series.find((s) => s.smallest) ?? series[0]
  const others = series.filter((s) => s !== main)
  const colors = [COLORS.second, COLORS.noAid, COLORS.textSecondary]
  const ns = series.flatMap((s) => s.points.map((p) => p.n))
  const lo = Math.min(...ns, plannedN)
  const hi = Math.max(...ns, plannedN)
  const pad = Math.max((hi - lo) * 0.08, 4)
  const pctValue = (v) => v * 100
  const data = []
  const xs = main.points.map((p) => p.n)
  // The band: the upper edge, then the lower edge filled up to it.
  data.push(
    {
      type: 'scatter',
      mode: 'lines',
      x: xs,
      y: main.points.map((p) => pctValue(p.ci_high)),
      line: { width: 0 },
      hoverinfo: 'skip',
      showlegend: false,
    },
    {
      type: 'scatter',
      mode: 'lines',
      x: xs,
      y: main.points.map((p) => pctValue(p.ci_low)),
      line: { width: 0 },
      fill: 'tonexty',
      fillcolor: 'rgba(21, 101, 192, 0.16)',
      hoverinfo: 'skip',
      showlegend: false,
    },
  )
  const lineFor = (s, color, width) => ({
    type: 'scatter',
    mode: 'lines+markers',
    name: plain(s.name),
    x: s.points.map((p) => p.n),
    y: s.points.map((p) => pctValue(p.power)),
    line: { color, width },
    marker: { color, size: width > 2 ? 8 : 6 },
    customdata: s.points.map((p) => [
      `${(p.ci_low * 100).toFixed(1)}% to ${(p.ci_high * 100).toFixed(1)}%`,
      p.reps,
    ]),
    hovertemplate: `${plain(s.name)}<br>n = %{x}<br>power %{y:.1f}%<br>95% interval %{customdata[0]}<br>%{customdata[1]} simulated studies<extra></extra>`,
  })
  others.forEach((s, i) => data.push(lineFor(s, colors[i % colors.length], 2)))
  data.push(lineFor(main, COLORS.aid, 3))
  // Direct labels at the right end of each line (only when there are several lines).
  if (series.length > 1) {
    for (const [s, color] of [
      ...others.map((s, i) => [s, colors[i % colors.length]]),
      [main, COLORS.aid],
    ]) {
      const last = s.points[s.points.length - 1]
      data.push({
        ...labelTrace(last.n, pctValue(last.power), s.name, 'middle right'),
        textfont: { size: 13, color },
      })
    }
  }
  const targetPct = Math.round(target * 100)
  const layout = {
    ...baseLayout(series.length > 1 ? 360 : 320),
    margin: { l: 64, r: series.length > 1 ? 190 : 24, t: 28, b: 56 },
    xaxis: { ...axis(D.powerAxisX), range: [lo - pad, hi + pad] },
    yaxis: {
      ...axis(D.powerAxisY),
      range: [-5, 100],
      ticksuffix: '%',
      tickvals: [0, 20, 40, 60, 80, 100],
    },
    shapes: [
      {
        type: 'line',
        xref: 'paper',
        x0: 0,
        x1: 1,
        yref: 'y',
        y0: targetPct,
        y1: targetPct,
        line: { color: COLORS.zero, width: 1, dash: 'dot' },
      },
      {
        type: 'line',
        xref: 'x',
        x0: plannedN,
        x1: plannedN,
        yref: 'paper',
        y0: 0,
        y1: 1,
        line: { color: COLORS.trueValue, width: 2, dash: 'dash' },
      },
    ],
    annotations: [
      {
        xref: 'paper',
        yref: 'y',
        x: 0,
        y: targetPct,
        xanchor: 'left',
        yanchor: 'bottom',
        showarrow: false,
        text: plain(D.powerTargetLabel(targetPct)),
        font: { size: 13, color: COLORS.textSecondary },
      },
      {
        xref: 'x',
        yref: 'paper',
        x: plannedN,
        y: 1,
        xanchor: plannedN >= lo + (hi - lo) * 0.45 ? 'right' : 'left',
        yanchor: 'bottom',
        showarrow: false,
        text: plain(D.powerPlannedLabel(plannedN)),
        font: { size: 13, color: COLORS.trueValue },
      },
    ],
  }
  return { data, layout, config: CONFIG }
}
