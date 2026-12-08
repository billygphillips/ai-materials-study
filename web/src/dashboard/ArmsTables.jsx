import { D } from './strings.js'

// The aid arms and the planned comparisons, shared by Setup, Design and Data. Every value comes
// from the API and is shown as plain text. The source is for the researcher: participants are
// never told it.
export function ArmsTable({ arms, headingId }) {
  return (
    <>
      <h2 id={headingId}>{D.armsHeading}</h2>
      <p className="muted small">
        {D.armsLead}{' '}
        {new Set(arms.map((a) => a.participant_label).filter((l) => l !== null)).size > 1
          ? D.armsLeadManyLabels
          : D.armsLeadOneLabel}
      </p>
      <div className="table-scroll">
        <table className="plain" data-testid="arms-table">
          <thead>
            <tr>
              <th scope="col">{D.armsColArm}</th>
              <th scope="col">{D.armsColLabel}</th>
              <th scope="col">{D.armsColSource}</th>
              <th scope="col">{D.armsColSeen}</th>
              <th scope="col">{D.armsColLibrary}</th>
            </tr>
          </thead>
          <tbody>
            {arms.map((arm) => (
              <tr key={arm.name}>
                <th scope="row">
                  <code>{arm.name}</code>
                </th>
                <td>{arm.label}</td>
                <td>{D.sourceWords[arm.source] ?? arm.source}</td>
                <td>{arm.participant_label ?? D.armsNoAidSeen}</td>
                <td>{arm.aid_library ? <code>{arm.aid_library}</code> : D.armsNoLibrary}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  )
}

export function ComparisonsList({ comparisons }) {
  return (
    <>
      <h3>{D.comparisonsHeading}</h3>
      <p className="muted small">{D.comparisonsLead(comparisons.length)}</p>
      <ul data-testid="comparisons">
        {comparisons.map((c) => (
          <li key={c.name}>
            <code>{c.name}</code> ({D.comparisonKinds[c.kind]})
          </li>
        ))}
      </ul>
    </>
  )
}
