import { Suspense, lazy } from 'react'

// Lazy-load the map: MapLibre adds ~800 KB; defer until a plan is shown.
const RouteMap = lazy(() => import('./RouteMap'))

function formatHM(totalMinutes) {
  const h = Math.floor(totalMinutes / 60)
  const m = totalMinutes % 60
  return `${h}h ${String(m).padStart(2, '0')}m`
}

export default function TripResults({ plan }) {
  const { summary, route, stops, daily_logs } = plan

  return (
    <section className="results">
      <header className="summary-card">
        <h2>Trip summary</h2>
        <dl>
          <div><dt>Total distance</dt><dd>{summary.total_distance_miles} mi</dd></div>
          <div><dt>Total duration</dt><dd>{formatHM(summary.total_duration_minutes)}</dd></div>
          <div><dt>Daily logs generated</dt><dd>{daily_logs.length}</dd></div>
          <div><dt>Stops</dt><dd>{stops.length}</dd></div>
        </dl>
        {summary.warnings && summary.warnings.length > 0 && (
          <div className="warnings-banner" role="alert">
            <strong>Warnings:</strong>
            <ul>
              {summary.warnings.map((w, i) => <li key={i}>{w}</li>)}
            </ul>
          </div>
        )}
      </header>

      <section className="map-section">
        <h2>Route</h2>
        <Suspense fallback={<div className="map-loading">Loading map…</div>}>
          <RouteMap legs={route.legs} />
        </Suspense>
      </section>

      <section className="stops-section">
        <h2>Operational stops</h2>
        <ol className="stops-list">
          {stops.map((s, i) => (
            <li key={i}>
              <strong>{s.kind.replace(/_/g, ' ')}</strong> — {s.location}
              <span className="stop-minutes">{s.minutes} min</span>
            </li>
          ))}
        </ol>
      </section>
    </section>
  )
}
