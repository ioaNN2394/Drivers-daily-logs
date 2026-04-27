import { useMemo, useState } from 'react'
import { planTrip } from './api/client'
import TripForm from './components/TripForm'
import TripResults from './components/TripResults'
import DailyLogsSection from './components/DailyLogsSection'
import './App.css'

export default function App() {
  const [plan, setPlan] = useState(null)
  const [error, setError] = useState(null)
  const [loading, setLoading] = useState(false)

  const handleSubmit = async (payload) => {
    setLoading(true)
    setError(null)
    try {
      const result = await planTrip(payload)
      setPlan(result)
    } catch (e) {
      setError(e.message)
      setPlan(null)
    } finally {
      setLoading(false)
    }
  }

  // Stable references so memoized DailyLogSheet entries don't re-render
  // every time React re-evaluates App.
  const dailyLogs = useMemo(() => plan?.daily_logs || [], [plan])
  const trip = useMemo(() => plan?.request, [plan])

  return (
    <>
      <div className="app-shell">
        <header>
          <h1>ELD Trip Planner</h1>
          <p className="lede">
            Plan a property-carrying trip and generate compliant Driver&rsquo;s
            Daily Logs (70&nbsp;hr / 8&nbsp;day cycle).
          </p>
        </header>

        <TripForm onSubmit={handleSubmit} loading={loading} />

        {error && <div className="error-banner">{error}</div>}
        {plan && <TripResults plan={plan} />}
      </div>

      {plan && <DailyLogsSection logs={dailyLogs} trip={trip} />}
    </>
  )
}
