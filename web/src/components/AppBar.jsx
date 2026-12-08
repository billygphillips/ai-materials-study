import { NavLink } from 'react-router'
import { useInstance } from '../instance.jsx'
import Tag from './Tag.jsx'

// The documentation site (GitHub Pages) and the code. Not secrets; fixed for this project.
export const DOCS_URL = 'https://billygphillips.github.io/ai-materials-study/'
export const DOCS_PAGES_URL = `${DOCS_URL}docs/`
export const GITHUB_URL = 'https://github.com/billygphillips/ai-materials-study'

// The researcher-side bar. Participant pages use ParticipantHeader instead.
export default function AppBar({ bare = false }) {
  const { mode } = useInstance()
  return (
    <header className="appbar">
      <div className="appbar-inner">
        <NavLink to="/" className="appname" end>
          StudyRig
        </NavLink>
        {!bare && <span className="appdesc">Experiment template</span>}
        {mode === 'demo' && <Tag demo>Demo</Tag>}
        {!bare && (
          <nav className="appnav" aria-label="Main">
            <NavLink to="/" end>
              Studies
            </NavLink>
            <a href={DOCS_URL}>Documentation</a>
            <a href={GITHUB_URL}>GitHub</a>
          </nav>
        )}
      </div>
    </header>
  )
}
