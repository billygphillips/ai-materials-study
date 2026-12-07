import { Outlet } from 'react-router'
import AppBar from './AppBar.jsx'
import { useInstance } from '../instance.jsx'

// Frame for every researcher-side page: skip link, app bar, page, footer.
export default function AppLayout() {
  const { version } = useInstance()
  return (
    <>
      <a className="skip-link" href="#main">
        Skip to content
      </a>
      <AppBar />
      <Outlet />
      <footer className="appfoot">
        <span>Personal project by Billy Phillips. Not an official tool of any institution.</span>
        <span className="mono">StudyRig{version ? ` v${version}` : ''}</span>
      </footer>
    </>
  )
}
