import { useRef, useState } from 'react'
import { ApiError, planTrip } from './api'
import { HeatControls } from './components/HeatControls'
import { Legend } from './components/Legend'
import { MapView } from './components/MapView'
import { RouteCards } from './components/RouteCards'
import { TripForm } from './components/TripForm'
import type { PlanRequest, PlanResult } from './types'

type Status = 'idle' | 'loading' | 'error' | 'done'

export default function App() {
  const [status, setStatus] = useState<Status>('idle')
  const [result, setResult] = useState<PlanResult | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [selectedId, setSelectedId] = useState('A')
  const [heatVisible, setHeatVisible] = useState(true)
  const [heatHour, setHeatHour] = useState(0)
  const controller = useRef<AbortController | null>(null)

  async function run(request: PlanRequest) {
    controller.current?.abort()
    const mine = new AbortController()
    controller.current = mine
    setStatus('loading')
    setError(null)
    try {
      const data = await planTrip(request, mine.signal)
      setResult(data)
      setSelectedId(data.recommendation.route_id)
      setHeatHour(0)
      setStatus('done')
    } catch (err) {
      if (err instanceof DOMException && err.name === 'AbortError') return
      setResult(null)
      setError(err instanceof ApiError ? err.message : 'Something went wrong. Please try again.')
      setStatus('error')
    }
  }

  const loading = status === 'loading'

  return (
    <div className="app">
      <aside className="panel">
        <header>
          <h1>Weather-aware truck routing</h1>
          <p>Three route options, scored by the weather you will actually drive through.</p>
        </header>
        <TripForm loading={loading} onSubmit={run} />

        {status === 'error' && <div className="banner error" role="alert">{error}</div>}
        {loading && (
          <div className="banner info" role="status">
            <span className="spinner" /> Building 3 routes and reading the forecast. The first search for a trip takes
            a few seconds; repeats are instant.
          </div>
        )}

        {result && (
          <>
            <div className="recommendation">
              <span className="badge">★ Recommended</span>
              <p>{result.recommendation.reason}</p>
            </div>
            {result.warnings.map((w) => (
              <div className="banner warn" key={w}>{w}</div>
            ))}
            <RouteCards routes={result.routes} selectedId={selectedId} onSelect={setSelectedId} />
            <p className="meta">
              {result.meta.cached ? 'Served from cache' : 'Computed'} in {(result.meta.elapsed_ms / 1000).toFixed(2)} s ·{' '}
              {result.meta.weather_points} weather points · times shown in your local time zone
            </p>
          </>
        )}
        {status === 'idle' && (
          <p className="empty">Enter a trip to compare routes, checkpoints and the weather heatmap.</p>
        )}
      </aside>

      <main className="stage">
        <MapView result={result} selectedId={selectedId} onSelectRoute={setSelectedId}
                 heatVisible={heatVisible} heatHour={heatHour} />
        <Legend />
        {result && (
          <HeatControls heatmap={result.heatmap} visible={heatVisible} hour={heatHour}
                        onVisible={setHeatVisible} onHour={setHeatHour} />
        )}
        {loading && <div className="map-loading"><span className="spinner" /> Loading routes…</div>}
      </main>
    </div>
  )
}
