import { useOutletContext } from 'react-router'
import { ArmsTable, ComparisonsList } from './ArmsTables.jsx'
import { TourBox, useTargetClass } from './TourContext.jsx'
import { D } from './strings.js'
import { armBalanceSentence, armByTaskText, balanceSentence } from './view.js'

// Design: how participants are assigned. Everything comes from the engine through
// GET /api/studies/:id/design and is shown as plain text.
export default function DesignPage() {
  const { design } = useOutletContext()
  const cellsClass = useTargetClass('tour-cells')
  const balanceClass = useTargetClass('tour-balance')
  const between = design.design === 'between'
  const arms = design.arms?.length > 0
  const tasks = design.task_types
  const rules = design.rules
  return (
    <>
      <h1>{D.designHeading}</h1>
      <p className="lead">{D.designLead}</p>

      <section className="box" aria-labelledby="design-summary">
        <h2 id="design-summary">{D.designSummary}</h2>
        <table className="kv wide">
          <tbody>
            <tr>
              <th scope="row">{D.rowDesign}</th>
              <td>{D.designWords[design.design]}</td>
            </tr>
            <tr>
              <th scope="row">{D.rowConditions}</th>
              <td>
                {arms
                  ? D.armsSummary(design.arms.length)
                  : design.conditions.map((c) => c.label).join(D.conditionsJoin)}
              </td>
            </tr>
            <tr>
              <th scope="row">{D.rowTaskTypes}</th>
              <td>
                <code>{tasks.join(', ')}</code>
              </td>
            </tr>
            <tr>
              <th scope="row">{D.rowItems}</th>
              <td>{rules.items_per_block}</td>
            </tr>
            <tr>
              <th scope="row">{D.rowOrder}</th>
              <td>
                <code>{rules.task_order}</code>
              </td>
            </tr>
            <tr>
              <th scope="row">{D.rowAssignment}</th>
              <td>
                <code>{rules.condition_assignment}</code>
              </td>
            </tr>
            <tr>
              <th scope="row">{D.rowStarting}</th>
              <td>
                <code>{rules.starting_condition}</code>
              </td>
            </tr>
            {rules.planned_n !== null && (
              <tr>
                <th scope="row">{D.rowPlanned}</th>
                <td>{rules.planned_n}</td>
              </tr>
            )}
          </tbody>
        </table>
      </section>

      {arms && (
        <section className="box" aria-labelledby="design-arms">
          <ArmsTable arms={design.arms} headingId="design-arms" />
          <p className="muted small">{D.designArmsLead}</p>
          <ComparisonsList comparisons={design.comparisons} />
        </section>
      )}

      <TourBox target="tour-cells" />
      <section className={`box ${cellsClass}`} aria-labelledby="design-cells">
        <h2 id="design-cells">{D.cellsHeading}</h2>
        <p className="muted small">{D.cellsLead(design.cells.length)}</p>
        <div className="table-scroll">
          <table className="plain">
            <thead>
              <tr>
                <th scope="col">{D.colCell}</th>
                {between && <th scope="col">{arms ? D.colArmCondition : D.colCondition}</th>}
                <th scope="col">{D.colTaskOrder}</th>
                {arms ? (
                  !between && <th scope="col">{D.colArmEachBlock}</th>
                ) : (
                  <>
                    <th scope="col">{D.colAided}</th>
                    <th scope="col">{D.colUnaided}</th>
                  </>
                )}
              </tr>
            </thead>
            <tbody>
              {design.cells.map((cell) => (
                <tr key={cell.id}>
                  <th scope="row">
                    <code>{cell.id}</code>
                  </th>
                  {between && (
                    <td>
                      <code>{cell.condition}</code>
                    </td>
                  )}
                  <td>
                    <code>{cell.task_order.join(' → ')}</code>
                  </td>
                  {arms ? (
                    !between && (
                      <td>
                        <code>{armByTaskText(cell)}</code>
                      </td>
                    )
                  ) : (
                    <>
                      <td>
                        {cell.aided.length ? <code>{cell.aided.join(', ')}</code> : D.noneCell}
                      </td>
                      <td>
                        {cell.unaided.length ? <code>{cell.unaided.join(', ')}</code> : D.noneCell}
                      </td>
                    </>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <TourBox target="tour-balance" />
      <section className={`box ${balanceClass}`} aria-labelledby="design-balance">
        <h2 id="design-balance">{D.balanceHeading}</h2>
        <p className="muted small">{D.balanceLead}</p>
        {arms ? (
          <ArmBalance balance={design.balance} between={between} arms={design.arms} />
        ) : (
          <BalanceTable balance={design.balance} between={between} />
        )}
        {design.balance.first_block_aided_share !== null && (
          <p className="small">{D.firstBlockAided(design.balance.first_block_aided_share)}</p>
        )}
        <p className="caption">
          {arms ? armBalanceSentence(design.balance) : balanceSentence(design.balance)}
        </p>
      </section>
    </>
  )
}

// The arm balance: how often each task type gets each arm and each arm takes each block
// position (within), or how many cells each arm has (between: the ordinary condition table).
function ArmBalance({ balance, between, arms }) {
  if (between) return <BalanceTable balance={balance} between />
  const names = arms.map((a) => a.name)
  const grid = (title, rows, label) => (
    <div className="table-scroll">
      <table className="plain">
        <caption className="visually-hidden">{title}</caption>
        <thead>
          <tr>
            <th scope="col">{label}</th>
            {names.map((name) => (
              <th scope="col" className="num" key={name}>
                {D.colTaskArmCells(name)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {Object.entries(rows).map(([key, counts]) => (
            <tr key={key}>
              <th scope="row">
                <code>{key}</code>
              </th>
              {names.map((name) => (
                <td className="num" key={name}>
                  {counts[name] ?? 0}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
  return (
    <>
      <p className="muted small">{D.armRotationLead}</p>
      {grid(D.armRotationHeading, balance.per_task_arm, D.colTask)}
      {grid(D.armRotationHeading, balance.per_position_arm, D.colPositionLabel)}
    </>
  )
}

function BalanceTable({ balance, between }) {
  if (between) {
    return (
      <table className="plain">
        <thead>
          <tr>
            <th scope="col">{D.colCondition}</th>
            <th scope="col" className="num">
              {D.colCells}
            </th>
          </tr>
        </thead>
        <tbody>
          {Object.entries(balance.per_condition).map(([name, count]) => (
            <tr key={name}>
              <th scope="row">
                <code>{name}</code>
              </th>
              <td className="num">{count}</td>
            </tr>
          ))}
        </tbody>
      </table>
    )
  }
  const entries = Object.entries(balance.per_task)
  const positions = entries[0]?.[1].position_counts.length ?? 0
  return (
    <div className="table-scroll">
      <table className="plain">
        <thead>
          <tr>
            <th scope="col">{D.colTask}</th>
            <th scope="col" className="num">
              {D.colAidedIn}
            </th>
            <th scope="col" className="num">
              {D.colUnaidedIn}
            </th>
            {Array.from({ length: positions }, (_, i) => (
              <th scope="col" className="num" key={i}>
                {D.colPosition(i + 1)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {entries.map(([task, t]) => (
            <tr key={task}>
              <th scope="row">
                <code>{task}</code>
              </th>
              <td className="num">{t.aided_cells}</td>
              <td className="num">{t.unaided_cells}</td>
              {t.position_counts.map((count, i) => (
                <td className="num" key={i}>
                  {count}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
