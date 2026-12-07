import { Link } from 'react-router'

export default function NotFoundPage() {
  return (
    <main id="main" className="page page-narrow">
      <h1>Page not found</h1>
      <p>
        There is nothing at this address. <Link to="/">Go to the start page</Link>.
      </p>
    </main>
  )
}
