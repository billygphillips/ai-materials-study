import { Outlet } from 'react-router'

// Frame for participant pages. The page itself renders the header (it needs the session's
// mode and title), so this only adds the skip link and the wrapper.
export default function ParticipantLayout() {
  return (
    <div className="participant">
      <a className="skip-link" href="#main">
        Skip to content
      </a>
      <Outlet />
    </div>
  )
}
