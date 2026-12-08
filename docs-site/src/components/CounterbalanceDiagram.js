import React from 'react';
import data from './counterbalance_cells.json';

// Cells c01 to c03 of config/arms_demo.yaml, in block order, from counterbalance_cells.json
// (tests/test_design_tables.py checks the file against build_cells). The colours are CSS
// variables set in src/css/custom.css, one set for the light theme and one for the dark theme.
const ARM_CLASS = {ai_strategy: 'cb-ai', generic_tip: 'cb-tip', no_aid: 'cb-none'};
const BLOCK_W = 128;
const BLOCK_H = 58;
const GAP = 6;
const X0 = 46;
const Y0 = 28;
const ROW = BLOCK_H + 12;

export default function CounterbalanceDiagram() {
  const height = Y0 + data.cells.length * ROW;
  return (
    <figure className="cb-figure">
      <svg
        className="cb-svg"
        viewBox={`0 0 450 ${height}`}
        role="img"
        aria-labelledby="cb-title cb-desc">
        <title id="cb-title">Three counterbalancing cells of a study with two aids and no aid</title>
        <desc id="cb-desc">
          A grid with one row per cell and one column per block position. In cell c01 the blocks
          are truth_chain with ai_strategy, swap_tracking with generic_tip and order_deduction
          with no_aid. In c02 the task types move one place to the left and the arms shift by one
          step among the task types, so the blocks are swap_tracking with no_aid, order_deduction with
          ai_strategy and truth_chain with generic_tip. In c03 both move once more.
        </desc>
        {[1, 2, 3].map((n, i) => (
          <text key={n} className="cb-text cb-head" x={X0 + i * (BLOCK_W + GAP) + BLOCK_W / 2} y="15" textAnchor="middle">
            Block {n}
          </text>
        ))}
        {data.cells.map((cell, r) => (
          <g key={cell.id}>
            <text className="cb-text cb-head" x="0" y={Y0 + r * ROW + BLOCK_H / 2 + 5}>
              {cell.id}
            </text>
            {cell.blocks.map(([task, arm], i) => {
              const x = X0 + i * (BLOCK_W + GAP);
              const y = Y0 + r * ROW;
              return (
                <g key={task} className={ARM_CLASS[arm]}>
                  <rect className="cb-box" x={x} y={y} width={BLOCK_W} height={BLOCK_H} rx="4" />
                  <text className="cb-text" x={x + BLOCK_W / 2} y={y + 24} textAnchor="middle">
                    {task}
                  </text>
                  <text className="cb-text cb-arm" x={x + BLOCK_W / 2} y={y + 45} textAnchor="middle">
                    {arm}
                  </text>
                </g>
              );
            })}
          </g>
        ))}
      </svg>
      <figcaption>
        Figure 1. Cells c01 to c03 of <code>arms_demo</code>: each row is one cell, each box one
        block. Down the rows the order of task types rotates (a Latin square) and the arm given
        to each task type shifts by one step. Cells c04 to c09 cross the three orders with the other
        rotations, so nine cells make every task type meet every arm three times and put every arm in every
        position three times.
      </figcaption>
    </figure>
  );
}
