import { memo } from 'react'
import './DailyLogSheet.css'
import {
  BOT_GRID,
  FIFTH_BOT,
  FIFTH_TOP,
  FIFTH_H,
  HOUR_LABELS,
  HOUR_W,
  LABEL_H,
  LBL2_BOT,
  ROW_H,
  ROWS,
  TOP_GRID,
  TOTAL_H,
  TOTAL_W,
  buildDutyPath,
} from './timeGrid'

// ---------- Helpers ----------

function pad(value, width) {
  const s = (value ?? '').toString()
  if (s.length >= width) return s.slice(0, width)
  return s.padStart(width, '0')
}

// All paper-form text fields that are not provided by the request fall back
// to "N/A" so the rendered sheet never shows an empty underline.
function orNA(value) {
  const s = (value ?? '').toString().trim()
  return s.length ? s : 'N/A'
}

function splitDate(isoDate) {
  // ISO YYYY-MM-DD -> { mm, dd, yy } as 2-character strings.
  const [y, m, d] = isoDate.split('-')
  return { mm: m, dd: d, yy: y.slice(2) }
}

function minutesToHM(totalMinutes) {
  const v = totalMinutes || 0
  const h = Math.floor(v / 60)
  const m = v % 60
  return { h: pad(h, 2), m: pad(m, 2) }
}

/**
 * Round each duty-status total to a 15-minute multiple while preserving the
 * exact daily total (24h). Uses largest-remainder distribution: floor each
 * value, then add 15-minute units to the rows with the biggest fractional
 * remainder until the sum matches the (rounded) target.
 */
function roundTotalsTo15(totals) {
  const order = ['OFF_DUTY', 'SLEEPER', 'DRIVING', 'ON_DUTY_NOT_DRIVING']
  const raw = order.map((k) => totals[k] || 0)
  const totalRaw = raw.reduce((a, b) => a + b, 0)
  const target = Math.round(totalRaw / 15) * 15

  const out = raw.map((v) => Math.floor(v / 15) * 15)
  let needed = (target - out.reduce((a, b) => a + b, 0)) / 15

  const remainders = raw
    .map((v, i) => ({ idx: i, rem: v - out[i] }))
    .sort((a, b) => b.rem - a.rem)

  for (let i = 0; i < needed && i < remainders.length; i++) {
    out[remainders[i].idx] += 15
  }

  return Object.fromEntries(order.map((k, i) => [k, out[i]]))
}

function formatTime(iso) {
  // Render in the home-terminal time base (UTC by default), not the user's
  // browser timezone. FMCSA requires a single time base across the 24-hour
  // log even when the trip crosses other zones, so all rows in the log
  // (header, grid, table) must agree.
  const d = new Date(iso)
  return d.toLocaleTimeString('en-US', {
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
    timeZone: 'UTC',
  })
}

function CharBoxes({ text, count, className = '' }) {
  // Render `count` boxes filled with the characters of `text` (left-aligned).
  // Missing characters render as empty boxes, exactly like the paper form.
  const chars = (text || '').split('')
  const cells = Array.from({ length: count }, (_, i) => chars[i] || '')
  return (
    <div className={`dls-box-row ${className}`}>
      {cells.map((c, i) => (
        <div className="dls-char-box" key={i}>{c}</div>
      ))}
    </div>
  )
}

function eventDescription(event) {
  switch (event) {
    case 'PICKUP': return 'Pickup / 1 hr'
    case 'DROPOFF': return 'Dropoff / 1 hr'
    case 'FUEL': return 'Fuel stop / 30 min'
    case 'BREAK_30': return '30 min break'
    case 'REST_10H': return '10 hour break'
    case 'RESTART_34H': return '34 hour restart'
    case 'OFF_DUTY': return 'Off duty'
    default: return ''
  }
}

function extractStateAbbr(label) {
  // Pull the trailing two-letter US state abbreviation from a "City, ST"
  // style label (or "near City, ST"). Returns null if not detectable.
  const m = (label || '').match(/,\s*([A-Z]{2})\s*$/)
  return m ? m[1] : null
}

/**
 * Per FMCSA the Remarks entry must record the location where the duty-
 * status change occurred (a single point), not a route. This decomposes the
 * planner's transit-style labels into:
 *   - location: the city/state at the moment of the change (the origin)
 *   - contextNote: optional context (Destination, Departed, Vicinity)
 *
 * Examples:
 *   "Miami, FL → Chicago, IL"  -> { location: "Miami, FL",
 *                                   contextNote: "Destination: Chicago, IL" }
 *   "Departed Chicago, IL"     -> { location: "Chicago, IL",
 *                                   contextNote: "Departed" }
 *   "Driving near Chicago, IL" -> { location: "Chicago, IL",
 *                                   contextNote: "" }
 *   "near Chicago, IL"         -> { location: "Chicago, IL",
 *                                   contextNote: "" }
 */
function decomposeLocation(label) {
  if (!label) return { location: '', contextNote: '' }
  if (label.includes(' → ')) {
    const [origin, dest] = label.split(' → ').map((s) => s.trim())
    return { location: origin, contextNote: `Destination: ${dest}` }
  }
  if (label.startsWith('Departed ')) {
    return { location: label.slice('Departed '.length).trim(), contextNote: 'Departed' }
  }
  if (label.startsWith('Driving near ')) {
    return { location: label.slice('Driving near '.length).trim(), contextNote: '' }
  }
  if (label.startsWith('near ')) {
    return { location: label.slice('near '.length).trim(), contextNote: '' }
  }
  return { location: label, contextNote: '' }
}

function statusName(status) {
  switch (status) {
    case 'OFF_DUTY': return 'Off Duty'
    case 'SLEEPER': return 'Sleeper Berth'
    case 'DRIVING': return 'Driving'
    case 'ON_DUTY_NOT_DRIVING': return 'On Duty Not Driving'
    default: return status
  }
}

/**
 * Derive a remark entry for every duty-status change in the day. Each
 * transition produces one row: hora + ubicación + nuevo estado, plus the
 * specific event detail (Pickup, Fuel, 30 min break, 10 hour break, etc.).
 * State-line crossings are surfaced as an extra note.
 */
function buildRemarkEntries(segments, dayStartIso) {
  const entries = []
  let lastStatus = null
  let lastState = null
  for (const seg of segments || []) {
    if (!seg.location) continue
    if (seg.status === lastStatus) continue
    // State-crossing is detected against the *origin* state of the new
    // segment (where the change actually happened), not the destination.
    const { location: originLabel } = decomposeLocation(seg.location)
    const state = extractStateAbbr(originLabel)
    const stateChanged = lastState && state && state !== lastState
    entries.push({
      time: seg.start,
      location: seg.location,
      status: seg.status,
      event: seg.event,
      stateCrossing: stateChanged ? `${lastState} → ${state}` : null,
    })
    lastStatus = seg.status
    if (state) lastState = state
  }
  return entries
}

function timeToPct(iso, dayStartIso) {
  // Snap to the nearest hour boundary so remark brackets line up with the
  // duty-path verticals (which are also snapped to whole hours).
  const t = new Date(iso).getTime()
  const d0 = new Date(dayStartIso).getTime()
  const minutes = (t - d0) / 60000
  const snappedHour = Math.round(minutes / 60)
  return Math.max(0, Math.min(100, (snappedHour * 60 / 1440) * 100))
}

function buildRemarkMarkers(segments, dayStartIso) {
  // Every non-driving segment with a location becomes a bracketed remark.
  // Start/end percentages are snapped to hour boundaries so the bracket
  // edges align with the duty-path verticals above.
  const HOUR_PCT = (60 / 1440) * 100
  const out = []
  for (const seg of segments || []) {
    if (seg.event === 'DRIVE') continue
    if (!seg.location) continue
    const startPct = timeToPct(seg.start, dayStartIso)
    let endPct = timeToPct(seg.end, dayStartIso)
    // Brief events that round to the same hour get expanded to a single-
    // hour bracket so they remain visible and aligned to a cell border.
    if (endPct <= startPct) endPct = Math.min(100, startPct + HOUR_PCT)
    out.push({
      startPct,
      endPct,
      location: seg.location,
      description: eventDescription(seg.event),
    })
  }
  return out
}

// ---------- Main component ----------

function DailyLogSheet({ log, trip, isMultiDay }) {
  const dayStart = `${log.date}T00:00:00Z`
  const dutyPath = buildDutyPath(log.segments, dayStart)
  const remarkMarkers = buildRemarkMarkers(log.segments, dayStart)
  const remarkEntries = buildRemarkEntries(log.segments, dayStart)
  const { mm, dd, yy } = splitDate(log.date)

  const rounded = roundTotalsTo15(log.totals_minutes || {})
  const tOff = minutesToHM(rounded.OFF_DUTY)
  const tSlp = minutesToHM(rounded.SLEEPER)
  const tDrv = minutesToHM(rounded.DRIVING)
  const tOnd = minutesToHM(rounded.ON_DUTY_NOT_DRIVING)
  const grandMin = Object.values(rounded).reduce((a, b) => a + b, 0)
  const tTotal = minutesToHM(grandMin)

  const driverInitials = (trip.driver_name || '')
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((w) => w[0]?.toUpperCase() || '')
    .join('')

  const milesValue = Math.round(log.miles_today || 0)
  const milesToday = pad(milesValue.toString(), 3)
  // No co-driver in the MVP, so total truck mileage mirrors total driving
  // miles today, zero-padded to the 4-character box (e.g. 355 -> "0355").
  const truckMileage = pad(milesValue.toString(), 4)

  // Vehicle numbers split into two halves around "/" if present.
  const [veh1 = '', veh2 = ''] = (trip.vehicle_numbers || '').split('/').map((s) => s.trim())

  return (
    <article className="dls-container" aria-label={`Daily log ${log.date}`}>
      <div className="dls-header">

        {/* ============ LEFT COLUMN ============ */}
        <div className="dls-left-col">
          <div className="dls-field-group">
            <span className="dls-field-label">Driver Number</span>
            <CharBoxes text={trip.driver_number || ''} count={7} />
          </div>

          <div className="dls-field-group">
            <span className="dls-field-label">Driver&rsquo;s Initials</span>
            <CharBoxes text={driverInitials} count={2} />
          </div>

          <div className="dls-signature-block">
            <div className="dls-text-line" style={{ width: '100%', borderBottomWidth: 2 }}>
              {orNA(trip.driver_name)}
            </div>
            <div className="dls-signature-caption">
              (DRIVER&rsquo;S SIGNATURE IN FULL) &nbsp; I certify these entries are true and correct:
            </div>
          </div>

          <div>
            <div className="dls-codriver-line">{orNA(trip.co_driver_name)}</div>
            <div className="dls-codriver-caption">(NAME OF CO-DRIVER)</div>
          </div>
        </div>

        {/* ============ CENTER COLUMN ============ */}
        <div className="dls-center-col">
          <div className="dls-title">DRIVER&rsquo;S DAILY LOG</div>
          <div className="dls-subtitle">(ONE CALENDAR DAY &mdash; 24 HOURS)</div>
          <div className="dls-subtitle">Cycle: 70 hr. / 8 day</div>

          <div className="dls-vehicle-row">
            <span className="dls-field-label">P</span>
            <div className="dls-text-line dls-vehicle-input">{orNA(veh1)}</div>
            <span className="dls-field-label">/T</span>
            <div className="dls-text-line dls-vehicle-input">{orNA(veh2)}</div>
          </div>
          <div className="dls-subtitle">VEHICLE NUMBERS &mdash; (SHOW EACH UNIT)</div>

          <div className="dls-truck-row">
            <span className="dls-field-label">T</span>
            <div className="dls-text-line dls-truck-input">N/A</div>
            <span className="dls-field-label">T</span>
            <div className="dls-text-line dls-truck-input">N/A</div>
            <span className="dls-field-label">T</span>
            <div className="dls-text-line dls-truck-input">N/A</div>
          </div>
        </div>

        {/* ============ RIGHT COLUMN ============ */}
        <div className="dls-right-col">
          <div className="dls-top-right">
            <div className="dls-original-text">
              <div><strong>ORIGINAL</strong>&mdash; Submit to carrier</div>
              <div><strong>DUPLICATE</strong>&mdash; Driver retain</div>
            </div>

            <div className="dls-date-block">
              <CharBoxes
                text={`${mm}${dd}${yy}`}
                count={6}
                className="dls-date-row"
              />
              <div className="dls-date-labels">
                <span>(MONTH)</span>
                <span>(DAY)</span>
                <span>(YEAR)</span>
              </div>
            </div>
          </div>

          <div className="dls-miles-block">
            <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center' }}>
              <CharBoxes text={milesToday} count={3} />
              <div className="dls-small-label">(TOTAL DRIVING MILES TODAY)</div>
            </div>

            <div className="dls-multiday-block">
              <div className="dls-multiday-checkbox">{isMultiDay ? '✓' : ''}</div>
              <span className="dls-miles-caption">(CHECK IF MULTIDAY LOG)</span>
            </div>
          </div>

          <div className="dls-end-date-section">
            <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center' }}>
              <CharBoxes text={truckMileage} count={4} />
              <div className="dls-small-label">(TOTAL TRUCK MILEAGE TODAY)</div>
            </div>

            <div className="dls-date-block">
              <div className="dls-end-date-label">(END DATE)</div>
              <CharBoxes
                text={isMultiDay ? `${mm}${dd}${yy}` : ''}
                count={6}
                className="dls-date-row"
              />
              <div className="dls-date-labels">
                <span>(MONTH)</span>
                <span>(DAY)</span>
                <span>(YEAR)</span>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* ============ HOME OFFICE / SAFETY RECORDS ============ */}
      <div className="dls-home-safety-row">
        <div className="dls-home-office-block">
          <div className="dls-text-line">{orNA(trip.carrier_address)}</div>
          <div className="dls-home-office-caption">(HOME OPERATING CENTER AND ADDRESS)</div>
        </div>
        <div className="dls-right-headings-block">
          <span className="dls-right-heading">{orNA(trip.carrier_name)}</span>
          <span className="dls-right-heading">
            Safety Records Maintained At Home Office
          </span>
        </div>
      </div>

      {/* ============ TIME GRID ============ */}
      <div className="dls-time-grid-section">
        <div className="dls-totals-headers-row">
          <div className="dls-totals-headers">
            <div>HOURS</div>
            <div>
              MINUTES<br />TO BE<br />
              <span className="dls-small">00, 15, 30, 45</span>
            </div>
          </div>
        </div>

        <div className="dls-grid-with-labels">
          <div className="dls-row-labels-col">
            <div className="dls-top-spacer" />
            <div className="dls-row-label">1: OFF DUTY</div>
            <div className="dls-row-label">
              2: SLEEPER<br />&nbsp;&nbsp;&nbsp;&nbsp;BERTH
            </div>
            <div className="dls-row-label">3: DRIVING</div>
            <div className="dls-row-label">
              <span>4: ON DUTY<span className="dls-small">(NOT DRIVING)</span></span>
            </div>
            <div className="dls-bottom-spacer" />
            <div className="dls-gap-spacer" />
            <div className="dls-fifth-spacer" />
          </div>

          <div className="dls-grid-col">
            <TimeGridSvg dutyPath={dutyPath} segments={log.segments} dayStart={dayStart} />
          </div>

          <div className="dls-totals-col">
            <div className="dls-totals-top-spacer" />
            <div className="dls-totals-content">
              {/* HOURS column */}
              <div className="dls-totals-half">
                <div className="dls-totals-half-main">
                  {/* row 1: OFF DUTY */}
                  <Cell>{tOff.h[0]}</Cell><Cell>{tOff.h[1]}</Cell>
                  {/* row 2: SLEEPER */}
                  <Cell>{tSlp.h[0]}</Cell><Cell>{tSlp.h[1]}</Cell>
                  {/* row 3: DRIVING */}
                  <Cell>{tDrv.h[0]}</Cell><Cell>{tDrv.h[1]}</Cell>
                  {/* row 4: ON DUTY */}
                  <Cell>{tOnd.h[0]}</Cell><Cell>{tOnd.h[1]}</Cell>
                </div>
                <div className="dls-totals-half-fifth">
                  <Cell>{tTotal.h[0]}</Cell><Cell>{tTotal.h[1]}</Cell>
                </div>
              </div>

              {/* MINUTES column */}
              <div className="dls-totals-half">
                <div className="dls-totals-half-main">
                  <Cell>{tOff.m[0]}</Cell><Cell>{tOff.m[1]}</Cell>
                  <Cell>{tSlp.m[0]}</Cell><Cell>{tSlp.m[1]}</Cell>
                  <Cell>{tDrv.m[0]}</Cell><Cell>{tDrv.m[1]}</Cell>
                  <Cell>{tOnd.m[0]}</Cell><Cell>{tOnd.m[1]}</Cell>
                </div>
                <div className="dls-totals-half-fifth">
                  <Cell>{tTotal.m[0]}</Cell><Cell>{tTotal.m[1]}</Cell>
                </div>
              </div>
            </div>
          </div>
        </div>

        <div className="dls-remarks-row">
          <div className="dls-remarks-side">REMARKS</div>
          <div className="dls-bracket-area">
            {remarkMarkers.map((m, i) => {
              const widthPct = m.endPct - m.startPct
              return (
                <div key={i}>
                  <div
                    className="dls-remark-bracket"
                    style={{
                      left: `${m.startPct}%`,
                      width: `${widthPct}%`,
                    }}
                  />
                  <div
                    className="dls-remark-leader"
                    style={{ left: `${m.startPct + widthPct / 2}%` }}
                  />
                  <div
                    className="dls-remark-label"
                    style={{ left: `${m.startPct + widthPct / 2}%` }}
                  >
                    <strong>{m.location}</strong>
                    <span>{m.description}</span>
                  </div>
                </div>
              )
            })}
          </div>
          <div className="dls-total-hours-side">
            <div className="dls-total-hours-label">TOTAL HOURS</div>
          </div>
        </div>

        {/* Textual remarks: one row per duty-status change with time,
            city/state and the new status, generated from the timeline. */}
        {remarkEntries.length === 0 ? (
          <p className="dls-remarks-empty">
            No duty-status changes on this day.
          </p>
        ) : (
          <table className="dls-remarks-table">
            <thead>
              <tr>
                <th scope="col">Time</th>
                <th scope="col">Location</th>
                <th scope="col">Duty status</th>
                <th scope="col">Event</th>
                <th scope="col">Notes</th>
              </tr>
            </thead>
            <tbody>
              {remarkEntries.map((r, i) => {
                const detail = eventDescription(r.event)
                const showDetail =
                  detail && r.event !== 'DRIVE' && r.event !== 'OFF_DUTY'
                const { location, contextNote } = decomposeLocation(r.location)
                return (
                  <tr key={i}>
                    <td className="dls-rt-time">{formatTime(r.time)}</td>
                    <td className="dls-rt-loc">{location}</td>
                    <td>{statusName(r.status)}</td>
                    <td className="dls-rt-event">
                      {showDetail ? detail : '—'}
                    </td>
                    <td className="dls-rt-notes">
                      {!contextNote && !r.stateCrossing && '—'}
                      {contextNote && (
                        <span className="dls-rt-note-item">{contextNote}</span>
                      )}
                      {r.stateCrossing && (
                        <span className="dls-rt-note-item dls-remark-state-cross">
                          State line crossing: {r.stateCrossing}
                        </span>
                      )}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        )}
      </div>

      {/* ============ BOTTOM SECTION ============ */}
      <div className="dls-bottom-section">
        <div className="dls-bottom-fields-row">
          <div className="dls-bottom-field">
            <div className="dls-bottom-field-line">
              <span className="dls-field-label">SHIPPER:</span>
              <div className="dls-text-line">{orNA(trip.carrier_name)}</div>
            </div>
            <div className="dls-bottom-field-line">
              <div className="dls-text-line">N/A</div>
            </div>
          </div>
          <div className="dls-bottom-field">
            <div className="dls-bottom-field-line">
              <span className="dls-field-label">COMMODITY:</span>
              <div className="dls-text-line">{orNA(trip.commodity)}</div>
            </div>
            <div className="dls-bottom-field-line">
              <div className="dls-text-line">N/A</div>
            </div>
          </div>
          <div className="dls-bottom-field">
            <div className="dls-bottom-field-line">
              <span className="dls-field-label">LOAD NO.:</span>
              <div className="dls-text-line">{orNA(trip.load_number)}</div>
            </div>
            <div className="dls-bottom-field-line">
              <div className="dls-text-line">N/A</div>
            </div>
          </div>
        </div>
      </div>
    </article>
  )
}

function Cell({ children }) {
  return <div className="dls-totals-cell">{children || ' '}</div>
}

// ---------- SVG grid (24h × 4 rows + 5th totals row) ----------

function buildDutyDots(segments, dayStartIso) {
  // Place a small dot at every status-transition vertex on the duty line.
  // X is snapped to the nearest hour boundary so dots land on cell edges,
  // matching the snapped duty path.
  if (!segments || segments.length === 0) return []
  const STATUS_TO_ROW = { OFF_DUTY: 0, SLEEPER: 1, DRIVING: 2, ON_DUTY_NOT_DRIVING: 3 }
  const dayStart = new Date(dayStartIso).getTime()
  const xOf = (iso) => {
    const minutes = (new Date(iso).getTime() - dayStart) / 60000
    const snappedHour = Math.round(minutes / 60)
    return Math.max(0, Math.min(TOTAL_W, snappedHour * HOUR_W))
  }
  const yOf = (status) =>
    TOP_GRID + (STATUS_TO_ROW[status] ?? 0) * ROW_H + ROW_H / 2

  const dots = []
  let prevStatus = null
  for (const seg of segments) {
    const x1 = xOf(seg.start)
    const x2 = xOf(seg.end)
    const y = yOf(seg.status)
    if (prevStatus && prevStatus !== seg.status) {
      dots.push({ x: x1, y: yOf(prevStatus) })
    }
    dots.push({ x: x1, y })
    dots.push({ x: x2, y })
    prevStatus = seg.status
  }
  return dots
}

function TimeGridSvg({ dutyPath, segments, dayStart }) {
  const ROW_MID_TICK = ROW_H / 2
  const ROW_SIDE_TICK = ROW_MID_TICK / 2
  const FIFTH_SIDE_TICK = Math.round(FIFTH_H * 0.6)

  return (
    <svg
      className="dls-time-grid-svg"
      viewBox={`0 0 ${TOTAL_W} ${TOTAL_H}`}
      preserveAspectRatio="none"
    >
      {/* Hour labels (top + middle) */}
      {HOUR_LABELS.map((lbl, i) => {
        const x = i * HOUR_W
        const cls = lbl === 'Midnight' || lbl === 'Noon' ? 'hour-label-special' : ''
        return (
          <g key={`l-${i}`}>
            <text x={x} y={LABEL_H - 4} textAnchor="middle" className={cls}>{lbl}</text>
            <text x={x} y={LBL2_BOT - 4} textAnchor="middle" className={cls}>{lbl}</text>
          </g>
        )
      })}

      {/* Outer frame */}
      <rect
        x={0} y={TOP_GRID} width={TOTAL_W} height={ROW_H * ROWS}
        fill="none" stroke="#1a4b9c" strokeWidth={1.4}
      />

      {/* Vertical hour separators */}
      {Array.from({ length: 23 }, (_, i) => i + 1).map((i) => (
        <line key={`v-${i}`}
          x1={i * HOUR_W} y1={TOP_GRID}
          x2={i * HOUR_W} y2={BOT_GRID}
          stroke="#1a4b9c" strokeWidth={0.9} />
      ))}

      {/* Horizontal row separators */}
      {Array.from({ length: ROWS - 1 }, (_, i) => i + 1).map((r) => (
        <line key={`h-${r}`}
          x1={0} y1={TOP_GRID + r * ROW_H}
          x2={TOTAL_W} y2={TOP_GRID + r * ROW_H}
          stroke="#1a4b9c" strokeWidth={0.9} />
      ))}

      {/* Quarter-hour ticks inside each row */}
      {Array.from({ length: ROWS }).map((_, r) =>
        Array.from({ length: 24 }).map((_, h) => {
          const xb = h * HOUR_W
          const yBot = TOP_GRID + (r + 1) * ROW_H
          return (
            <g key={`t-${r}-${h}`}>
              <line x1={xb + 12} y1={yBot - ROW_SIDE_TICK} x2={xb + 12} y2={yBot}
                stroke="#1a4b9c" strokeWidth={0.9} />
              <line x1={xb + 24} y1={yBot - ROW_MID_TICK} x2={xb + 24} y2={yBot}
                stroke="#1a4b9c" strokeWidth={0.9} />
              <line x1={xb + 36} y1={yBot - ROW_SIDE_TICK} x2={xb + 36} y2={yBot}
                stroke="#1a4b9c" strokeWidth={0.9} />
            </g>
          )
        })
      )}

      {/* Duty line (drawn on top of the grid) */}
      {dutyPath && <path d={dutyPath} className="dls-duty-line" />}

      {/* Red dots at every transition vertex */}
      {buildDutyDots(segments, dayStart).map((dot, i) => (
        <circle key={`d-${i}`} cx={dot.x} cy={dot.y} r={3.2} className="dls-duty-dot" />
      ))}

      {/* 5th row: top edge */}
      <line
        x1={0} y1={FIFTH_TOP} x2={TOTAL_W} y2={FIFTH_TOP}
        stroke="#1a4b9c" strokeWidth={1.4}
      />

      {/* 5th row: vertical separators including outer borders */}
      {Array.from({ length: 25 }).map((_, i) => (
        <line key={`fv-${i}`}
          x1={i * HOUR_W} y1={FIFTH_TOP}
          x2={i * HOUR_W} y2={FIFTH_BOT}
          stroke="#1a4b9c"
          strokeWidth={i === 0 || i === 24 ? 1.4 : 0.9} />
      ))}

      {/* 5th row: ticks (30min full height, 15/45 partial) */}
      {Array.from({ length: 24 }).map((_, h) => {
        const xb = h * HOUR_W
        return (
          <g key={`ft-${h}`}>
            <line x1={xb + 12} y1={FIFTH_TOP} x2={xb + 12} y2={FIFTH_TOP + FIFTH_SIDE_TICK}
              stroke="#1a4b9c" strokeWidth={0.9} />
            <line x1={xb + 24} y1={FIFTH_TOP} x2={xb + 24} y2={FIFTH_TOP + FIFTH_H}
              stroke="#1a4b9c" strokeWidth={0.9} />
            <line x1={xb + 36} y1={FIFTH_TOP} x2={xb + 36} y2={FIFTH_TOP + FIFTH_SIDE_TICK}
              stroke="#1a4b9c" strokeWidth={0.9} />
          </g>
        )
      })}
    </svg>
  )
}

// Sheets are pure functions of (log, trip, isMultiDay). Memoizing avoids
// re-rendering already-mounted sheets when the parent expands the visible
// window on scroll — only the newly added sheets render.
export default memo(DailyLogSheet, (prev, next) =>
  prev.log === next.log
  && prev.trip === next.trip
  && prev.isMultiDay === next.isMultiDay,
)
