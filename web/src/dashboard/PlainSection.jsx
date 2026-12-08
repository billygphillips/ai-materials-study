import { D } from './strings.js'

// An address under a study that is not a section.
export function DashboardNotFound() {
  return (
    <>
      <h1>{D.sectionNotFound}</h1>
      <p>{D.sectionNotFoundHelp}</p>
    </>
  )
}
