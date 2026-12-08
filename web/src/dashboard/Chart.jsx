import { useEffect, useRef } from 'react'

// Draws a Plotly spec. Plotly is large, so it is loaded the first time a chart is shown (its own
// file), not with the rest of the app. The numbers are always also in a table, and the box has a
// text alternative, so the chart itself need not be keyboard accessible.
export default function Chart({ spec, label, compact = false }) {
  const node = useRef(null)

  useEffect(() => {
    let cancelled = false
    let plotly = null
    import('plotly.js-basic-dist-min').then((module) => {
      if (cancelled || !node.current) return
      plotly = module.default ?? module
      plotly.react(node.current, spec.data, spec.layout, spec.config)
    })
    return () => {
      cancelled = true
      if (plotly && node.current) plotly.purge(node.current)
    }
  }, [spec])

  return (
    <div className="chart" role="img" aria-label={label}>
      <div className={compact ? 'chart-plot compact' : 'chart-plot'} ref={node} />
    </div>
  )
}
