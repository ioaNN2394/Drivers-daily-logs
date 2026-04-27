const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000/api'

export async function searchLocations(query, signal) {
  const q = (query || '').trim()
  if (q.length < 2) return []
  const response = await fetch(
    `${API_URL}/locations/search/?q=${encodeURIComponent(q)}&limit=6`,
    { signal },
  )
  if (!response.ok) throw new Error(`Search failed: HTTP ${response.status}`)
  const data = await response.json()
  return data.results || []
}

export async function planTrip(payload) {
  const response = await fetch(`${API_URL}/trips/plan/`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })

  const text = await response.text()
  let data = {}
  try {
    data = text ? JSON.parse(text) : {}
  } catch (e) {
    throw new Error('The server response was not valid JSON.')
  }

  if (!response.ok) {
    const message =
      data.error ||
      Object.entries(data)
        .map(([k, v]) => `${k}: ${Array.isArray(v) ? v.join(', ') : v}`)
        .join(' · ') ||
      `HTTP ${response.status}`
    throw new Error(message)
  }
  return data
}
