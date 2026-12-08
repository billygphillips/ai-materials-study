import React from 'react';
import data from './ci_example.json';

// Two 95% confidence intervals from the worked example on the simulation page, drawn from
// ci_example.json. `python -m cli simulation-example` writes that file from the real `simulate`
// and `analyze` output (CI checks it is current). Colours come from CSS variables in
// src/css/custom.css; the numbers are also written as text, so colour is never the only cue.
const W = 420;
const X0 = 16;
const X1 = 404;
const ROW = 62;
const Y0 = 14;

export default function CiDiagram() {
  const lows = data.rows.map((r) => r.low);
  const highs = data.rows.map((r) => r.high);
  const lo = Math.floor((Math.min(0, ...lows) - 1) / 5) * 5;
  const hi = Math.ceil((Math.max(data.effect_pp, ...highs) + 1) / 5) * 5;
  const x = (v) => X0 + ((v - lo) / (hi - lo)) * (X1 - X0);
  const axisY = Y0 + data.rows.length * ROW + 2;
  const height = axisY + 38;
  const ticks = [];
  for (let v = lo; v <= hi; v += 5) ticks.push(v);
  // The sentence about the intervals is worked out from the numbers, never typed in.
  const holdsTrue = data.rows.map((r) => r.low <= data.effect_pp && data.effect_pp <= r.high);
  const holdsZero = data.rows.map((r) => r.low <= 0 && 0 <= r.high);
  const all = (a) => a.every(Boolean);
  const none = (a) => !a.some(Boolean);
  const truthText = all(holdsTrue) ? 'Both intervals cross the dashed line' : none(holdsTrue) ? 'Neither interval crosses the dashed line' : 'Only one interval crosses the dashed line';
  const zeroText = none(holdsZero) ? 'neither crosses zero' : all(holdsZero) ? 'both cross zero' : 'only one crosses zero';
  const summary = data.rows
    .map((r) => `${r.label}: estimate ${r.estimate}, 95% CI ${r.low} to ${r.high}`)
    .join('. ');
  return (
    <figure className="ci-figure">
      <svg className="ci-svg" viewBox={`0 0 ${W} ${height}`} role="img" aria-labelledby="ci-title ci-desc">
        <title id="ci-title">Two 95% confidence intervals around a true effect of {data.effect_pp} points</title>
        <desc id="ci-desc">
          A horizontal axis in percentage points. A dashed vertical line marks the effect put into
          the simulation, {data.effect_pp} points, and a solid line marks zero. Each of two rows
          shows an estimate as a dot and its 95% confidence interval as a line. {summary}. {truthText} and {zeroText}.
        </desc>
        {data.rows.map((r, i) => {
          const y = Y0 + i * ROW;
          return (
            <g key={r.label}>
              <text className="ci-text" x={X0} y={y + 14}>
                <tspan className="ci-head">{r.label}: </tspan>
                {r.estimate} ({r.low} to {r.high})
              </text>
              <line className="ci-zero" x1={x(0)} x2={x(0)} y1={y + 22} y2={y + 52} />
              <line className="ci-truth" x1={x(data.effect_pp)} x2={x(data.effect_pp)} y1={y + 22} y2={y + 52} />
              <line className="ci-bar" x1={x(r.low)} x2={x(r.high)} y1={y + 36} y2={y + 36} />
              <line className="ci-bar" x1={x(r.low)} x2={x(r.low)} y1={y + 30} y2={y + 42} />
              <line className="ci-bar" x1={x(r.high)} x2={x(r.high)} y1={y + 30} y2={y + 42} />
              <circle className="ci-dot" cx={x(r.estimate)} cy={y + 36} r="4.5" />
            </g>
          );
        })}
        <line className="ci-axis" x1={X0} x2={X1} y1={axisY} y2={axisY} />
        {ticks.map((v) => (
          <g key={v}>
            <line className="ci-axis" x1={x(v)} x2={x(v)} y1={axisY} y2={axisY + 4} />
            <text className="ci-text ci-tick" x={x(v)} y={axisY + 17} textAnchor="middle">
              {v}
            </text>
          </g>
        ))}
        <text className="ci-text ci-tick" x={x(data.effect_pp)} y={axisY + 32} textAnchor="middle">
          put in
        </text>
      </svg>
      <figcaption>
        Figure 1. The two 95% confidence intervals from the example, in percentage points of
        accuracy. The dot is the estimate and the line is the interval. The dashed line is the effect put
        into the simulation ({data.effect_pp} points) and the solid line is zero. The numbers come from the
        commands shown above, run on {data.n} simulated people ({data.n_with} after the exclusions).
      </figcaption>
    </figure>
  );
}
