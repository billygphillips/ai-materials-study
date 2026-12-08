import { useRef, useState } from 'react'
import { useOutletContext } from 'react-router'
import { api, ApiError } from '../api.js'
import { TourBox, useTargetClass } from './TourContext.jsx'
import { D } from './strings.js'

// Export: one button that downloads the bundle. The request carries the researcher token in a
// header, so the file is fetched and then saved from the page (a plain link could not send it).
export default function ExportPage() {
  const { id, design, onUnauthorized } = useOutletContext()
  const [state, setState] = useState({ status: 'idle', message: '' })
  const busy = useRef(false)
  const exportClass = useTargetClass('tour-export')

  async function download() {
    if (busy.current) return
    busy.current = true
    setState({ status: 'working', message: D.exportPreparing })
    try {
      const { blob, name } = await api.studyExport(id)
      const url = URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = url
      link.download = name
      document.body.appendChild(link)
      link.click()
      link.remove()
      setTimeout(() => URL.revokeObjectURL(url), 1000)
      setState({ status: 'done', message: D.exportDone(name) })
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) onUnauthorized()
      setState({ status: 'error', message: D.exportFailed })
    } finally {
      busy.current = false
    }
  }

  return (
    <>
      <h1>{D.exportHeading}</h1>
      <p className="lead">{D.exportLead}</p>
      <TourBox target="tour-export" />
      <section className={`box ${exportClass}`} aria-labelledby="export-contents">
        <h2 id="export-contents">{D.exportContents}</h2>
        <ul>
          {D.exportFiles.map(([file, what]) => (
            <li key={file}>
              <code>{file}</code>: {what}
            </li>
          ))}
        </ul>
        {design?.arms?.length > 0 && <p className="small">{D.exportArms}</p>}
        <p className="muted small">{D.exportNot}</p>
        <p>
          <button
            type="button"
            className="btn btn-primary"
            onClick={download}
            disabled={state.status === 'working'}
          >
            {D.exportDownload}
          </button>
        </p>
        <p role="status" className={state.status === 'error' ? 'error-text' : 'muted'}>
          {state.message}
        </p>
      </section>
    </>
  )
}
