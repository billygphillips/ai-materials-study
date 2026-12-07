import { D } from './strings.js'

// A section that is not built yet: its name and one plain sentence on what it will contain.
export default function PlainSection({ section }) {
  return (
    <>
      <h1>{D.sections[section]}</h1>
      <div className="panel">
        <p>{D.upcoming[section]}</p>
      </div>
    </>
  )
}

// An address under a study that is not a section.
export function DashboardNotFound() {
  return (
    <>
      <h1>{D.sectionNotFound}</h1>
      <p>{D.sectionNotFoundHelp}</p>
    </>
  )
}
