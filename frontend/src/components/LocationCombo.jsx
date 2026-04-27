import { useEffect, useId, useRef, useState } from 'react'
import { searchLocations } from '../api/client'

const DEBOUNCE_MS = 280

/**
 * Typeahead combo box for location selection. As the user types, suggestions
 * are fetched from the backend (`/api/locations/search`) with debouncing.
 * Selecting a result fills the field with its display label and propagates
 * the value to the parent via `onChange`.
 */
export default function LocationCombo({
  label,
  value,
  onChange,
  required = false,
  placeholder = 'Type a city, town or address…',
}) {
  const id = useId()
  const [query, setQuery] = useState(value || '')
  const [results, setResults] = useState([])
  const [open, setOpen] = useState(false)
  const [highlight, setHighlight] = useState(-1)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const wrapperRef = useRef(null)
  const abortRef = useRef(null)

  // Keep the displayed text in sync if the parent resets the value.
  useEffect(() => { setQuery(value || '') }, [value])

  // Debounced search whenever the query changes by user input.
  useEffect(() => {
    if (!open) return
    const q = query.trim()
    if (q.length < 2) {
      setResults([])
      setError(null)
      return
    }

    const handle = setTimeout(async () => {
      if (abortRef.current) abortRef.current.abort()
      const ctrl = new AbortController()
      abortRef.current = ctrl
      setLoading(true)
      setError(null)
      try {
        const matches = await searchLocations(q, ctrl.signal)
        setResults(matches)
        setHighlight(matches.length ? 0 : -1)
      } catch (e) {
        if (e.name !== 'AbortError') setError(e.message)
      } finally {
        setLoading(false)
      }
    }, DEBOUNCE_MS)

    return () => clearTimeout(handle)
  }, [query, open])

  // Close the dropdown when clicking outside.
  useEffect(() => {
    function handleClick(e) {
      if (wrapperRef.current && !wrapperRef.current.contains(e.target)) {
        setOpen(false)
      }
    }
    document.addEventListener('mousedown', handleClick)
    return () => document.removeEventListener('mousedown', handleClick)
  }, [])

  const select = (loc) => {
    const display = loc.short_label || loc.label
    setQuery(display)
    onChange(display)
    setOpen(false)
    setHighlight(-1)
  }

  const handleKeyDown = (e) => {
    if (!open && (e.key === 'ArrowDown' || e.key === 'ArrowUp')) {
      setOpen(true)
      return
    }
    if (e.key === 'ArrowDown') {
      e.preventDefault()
      setHighlight((h) => Math.min(results.length - 1, h + 1))
    } else if (e.key === 'ArrowUp') {
      e.preventDefault()
      setHighlight((h) => Math.max(0, h - 1))
    } else if (e.key === 'Enter') {
      if (highlight >= 0 && results[highlight]) {
        e.preventDefault()
        select(results[highlight])
      }
    } else if (e.key === 'Escape') {
      setOpen(false)
    }
  }

  return (
    <div className="loc-combo" ref={wrapperRef}>
      <label htmlFor={id} className="loc-combo-label">
        {label}{required && <em> *</em>}
      </label>
      <div className="loc-combo-input-wrap">
        <input
          id={id}
          type="text"
          value={query}
          placeholder={placeholder}
          required={required}
          autoComplete="off"
          spellCheck={false}
          onChange={(e) => {
            setQuery(e.target.value)
            onChange(e.target.value)
            setOpen(true)
          }}
          onFocus={() => setOpen(true)}
          onKeyDown={handleKeyDown}
          aria-autocomplete="list"
          aria-expanded={open}
          aria-controls={`${id}-list`}
        />
        {loading && <span className="loc-combo-spinner" aria-hidden>…</span>}
      </div>

      {open && (results.length > 0 || error) && (
        <ul className="loc-combo-list" id={`${id}-list`} role="listbox">
          {error && <li className="loc-combo-error">{error}</li>}
          {results.map((loc, i) => (
            <li
              key={`${loc.label}-${i}`}
              role="option"
              aria-selected={i === highlight}
              className={
                'loc-combo-item' + (i === highlight ? ' is-highlighted' : '')
              }
              onMouseDown={(e) => { e.preventDefault(); select(loc) }}
              onMouseEnter={() => setHighlight(i)}
            >
              <span className="loc-combo-primary">
                {loc.short_label || loc.label}
              </span>
              {loc.short_label && loc.label !== loc.short_label && (
                <span className="loc-combo-secondary">{loc.label}</span>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
