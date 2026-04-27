// Geometry constants for the 24-hour duty grid. Mirrors the original
// form.html layout exactly: 52px hour columns, 38px duty rows, 14px label
// strips, 8px gap before the bottom totals row, and a 38px fifth row.

export const HOUR_W = 52
export const ROW_H = 38
export const LABEL_H = 20
export const ROWS = 4
export const GAP = 8
export const FIFTH_H = 38

export const TOP_GRID = LABEL_H
export const BOT_GRID = TOP_GRID + ROW_H * ROWS
export const LBL2_TOP = BOT_GRID
export const LBL2_BOT = LBL2_TOP + LABEL_H
export const FIFTH_TOP = LBL2_BOT + GAP
export const FIFTH_BOT = FIFTH_TOP + FIFTH_H
export const TOTAL_W = HOUR_W * 24
export const TOTAL_H = FIFTH_BOT

export const HOUR_LABELS = [
  'Midnight', '1', '2', '3', '4', '5', '6', '7', '8', '9', '10', '11',
  'Noon', '1', '2', '3', '4', '5', '6', '7', '8', '9', '10', '11',
]

export const STATUS_TO_ROW = {
  OFF_DUTY: 0,
  SLEEPER: 1,
  DRIVING: 2,
  ON_DUTY_NOT_DRIVING: 3,
}

export function statusToY(status) {
  const row = STATUS_TO_ROW[status] ?? 0
  return TOP_GRID + row * ROW_H + ROW_H / 2
}

export function timeToX(time, dayStart) {
  const minutes = (time.getTime() - dayStart.getTime()) / 60000
  return Math.max(0, Math.min(TOTAL_W, (minutes / 60) * HOUR_W))
}

/**
 * Snap a time-X coordinate to the nearest hour boundary so vertical
 * status-change jumps land on cell borders, never on the internal
 * quarter-hour ticks.
 */
export function timeToXSnapped(time, dayStart) {
  const minutes = (time.getTime() - dayStart.getTime()) / 60000
  const snappedHour = Math.round(minutes / 60)
  return Math.max(0, Math.min(TOTAL_W, snappedHour * HOUR_W))
}

/**
 * Build the SVG path string that draws the duty line for a list of segments
 * within a given day. The path is a sequence of horizontal runs at the row
 * Y of each status, connected by vertical jumps at every status change.
 * X coordinates are snapped to hour cell borders.
 */
export function buildDutyPath(segments, dayStartIso) {
  if (!segments || segments.length === 0) return ''
  const dayStart = new Date(dayStartIso)
  let d = ''
  let lastY = null
  for (const seg of segments) {
    const x1 = timeToXSnapped(new Date(seg.start), dayStart)
    const x2 = timeToXSnapped(new Date(seg.end), dayStart)
    const y = statusToY(seg.status)
    if (lastY === null) {
      d += `M ${x1} ${y} `
    } else if (lastY !== y) {
      d += `V ${y} `
    }
    d += `H ${x2} `
    lastY = y
  }
  return d.trim()
}
