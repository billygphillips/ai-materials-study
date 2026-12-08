import { useState } from 'react'
import { Outlet } from 'react-router'
import AppBar from './AppBar.jsx'
import { useInstance } from '../instance.jsx'

// Frame for every researcher-side page: skip link, app bar, page, footer.
export default function AppLayout() {
  const { version } = useInstance()
  // The neutral root page of a live copy asks for a bare bar: the name only.
  const [bare, setBare] = useState(false)
  return (
    <>
      <a className="skip-link" href="#main">
        Skip to content
      </a>
      <AppBar bare={bare} />
      <Outlet context={{ setBare }} />
      <footer className="appfoot">
        <span>Personal project by Billy Phillips. Not an official tool of any institution.</span>
        <span className="mono">StudyRig{version ? ` v${version}` : ''}</span>
      </footer>
    </>
  )
}
