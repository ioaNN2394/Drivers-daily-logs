import { useEffect, useMemo, useRef, useState } from 'react'
import DailyLogSheet from './DailyLogSheet/DailyLogSheet'

const INITIAL_WINDOW = 8
const PAGE_SIZE = 8
// Start loading the next page slightly before the sentinel actually enters
// the viewport so the user perceives the list as continuous.
const ROOT_MARGIN = '300px'

/**
 * Mounts the daily logs incrementally.
 *
 * The trip planner returns the *complete* set of RODS in the response; this
 * component is purely a presentation layer that:
 *   1. shows a stable summary (total count, date range, total miles),
 *   2. mounts only the first INITIAL_WINDOW sheets,
 *   3. observes a sentinel near the end of the list and expands the window
 *      by PAGE_SIZE every time the sentinel enters the viewport,
 *   4. memoizes each sheet so already-mounted DOM is never re-rendered
 *      when the window grows.
 */
export default function DailyLogsSection({ logs, trip }) {
  const [visibleCount, setVisibleCount] = useState(INITIAL_WINDOW)
  const sentinelRef = useRef(null)

  // Reset the visible window when the plan changes (e.g. user re-submits).
  useEffect(() => {
    setVisibleCount(INITIAL_WINDOW)
  }, [logs])

  const visibleLogs = useMemo(
    () => logs.slice(0, visibleCount),
    [logs, visibleCount],
  )

  const isMultiDay = logs.length > 1
  const hasMore = visibleCount < logs.length
  const remaining = Math.max(0, logs.length - visibleCount)

  const dateRange = useMemo(() => {
    if (logs.length === 0) return null
    const start = logs[0].date
    const end = logs[logs.length - 1].date
    return start === end ? start : `${start} → ${end}`
  }, [logs])

  const totalMiles = useMemo(
    () => logs.reduce((sum, l) => sum + (l.miles_today || 0), 0),
    [logs],
  )

  // IntersectionObserver: when the sentinel enters the viewport (or the
  // pre-load margin), expand the window by one page.
  useEffect(() => {
    if (!hasMore) return
    const node = sentinelRef.current
    if (!node) return

    const observer = new IntersectionObserver(
      ([entry]) => {
        if (entry.isIntersecting) {
          setVisibleCount((c) => Math.min(c + PAGE_SIZE, logs.length))
        }
      },
      { rootMargin: ROOT_MARGIN },
    )
    observer.observe(node)
    return () => observer.disconnect()
  }, [hasMore, logs.length])

  if (logs.length === 0) return null

  return (
    <section className="daily-logs-section">
      <div className="daily-logs-header">
        <h2>Daily logs</h2>
        <p className="daily-logs-summary">
          Showing <strong>{visibleLogs.length}</strong> of{' '}
          <strong>{logs.length}</strong>{' '}
          {logs.length === 1 ? 'log' : 'logs'}
          {dateRange && <> · {dateRange}</>}
          {' · '}
          {Math.round(totalMiles)} mi total
        </p>
      </div>

      <div className="daily-logs-toolbar">
        <button
          type="button"
          className="daily-logs-print"
          onClick={() => {
            // Most browsers use document.title as the suggested PDF
            // filename when printing. Temporarily set it to include the
            // date range so the saved file is named meaningfully.
            const originalTitle = document.title
            const range = logs.length === 1
              ? logs[0].date
              : `${logs[0].date}_to_${logs[logs.length - 1].date}`
            document.title = `Driver Daily Log - ${range}`
            window.print()
            // Restore after a tick (some browsers print asynchronously).
            setTimeout(() => { document.title = originalTitle }, 500)
          }}
        >
          Print / Save as PDF
        </button>
      </div>

      {visibleLogs.map((log) => (
        <DailyLogSheet
          key={log.date}
          log={log}
          trip={trip}
          isMultiDay={isMultiDay}
        />
      ))}

      {hasMore && (
        <div ref={sentinelRef} className="daily-logs-sentinel">
          <button
            type="button"
            className="daily-logs-loadmore"
            onClick={() =>
              setVisibleCount((c) => Math.min(c + PAGE_SIZE, logs.length))
            }
          >
            Load more · {remaining} remaining
          </button>
        </div>
      )}
    </section>
  )
}
