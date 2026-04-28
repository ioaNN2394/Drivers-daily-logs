import { useEffect } from 'react'

/**
 * Lightweight transient notification. Auto-dismisses after `durationMs`
 * (default 4 s); the parent owns the visibility state and the close
 * handler so multiple parts of the app can drive a single toast slot.
 */
export default function Toast({
  message,
  type = 'success',
  durationMs = 4000,
  onClose,
}) {
  useEffect(() => {
    if (!message) return undefined
    const id = setTimeout(onClose, durationMs)
    return () => clearTimeout(id)
  }, [message, durationMs, onClose])

  if (!message) return null

  return (
    <div
      className={`toast toast--${type}`}
      role={type === 'error' ? 'alert' : 'status'}
      aria-live="polite"
    >
      <span className="toast-icon" aria-hidden>
        {type === 'success' ? '✓' : type === 'error' ? '!' : 'i'}
      </span>
      <span className="toast-message">{message}</span>
      <button
        type="button"
        className="toast-close"
        onClick={onClose}
        aria-label="Dismiss notification"
      >
        ×
      </button>
    </div>
  )
}
