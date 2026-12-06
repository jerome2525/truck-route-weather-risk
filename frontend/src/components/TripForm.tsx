import { useState } from 'react'
import { nextHour, toLocalInputValue } from '../format'
import type { PlanRequest, Place } from '../types'
import { PlaceInput } from './PlaceInput'

interface Props {
  loading: boolean
  onSubmit: (request: PlanRequest) => void
}

const INTERVALS = [10, 25, 50] as const

export function TripForm({ loading, onSubmit }: Props) {
  const [origin, setOrigin] = useState<Place | null>(null)
  const [destination, setDestination] = useState<Place | null>(null)
  const [departure, setDeparture] = useState(toLocalInputValue(nextHour()))
  const [load, setLoad] = useState('40000')
  const [interval, setInterval] = useState<10 | 25 | 50>(25)
  const [problem, setProblem] = useState<string | null>(null)

  function submit(e: React.FormEvent) {
    e.preventDefault()
    const loadLb = Number(load)
    if (!origin || !destination) return setProblem('Pick the origin and destination from the suggestions.')
    if (!departure || Number.isNaN(new Date(departure).getTime())) return setProblem('Enter a departure date and time.')
    if (!Number.isInteger(loadLb) || loadLb < 0 || loadLb > 120000)
      return setProblem('Load weight must be a whole number of pounds between 0 and 120,000.')
    setProblem(null)
    onSubmit({
      origin,
      destination,
      departure: new Date(departure).toISOString(), // the browser's local time -> UTC
      load_lb: loadLb,
      interval_miles: interval,
    })
  }

  return (
    <form className="trip-form" onSubmit={submit} noValidate>
      <PlaceInput label="Origin" value={origin} onChange={setOrigin} disabled={loading} />
      <PlaceInput label="Destination" value={destination} onChange={setDestination} disabled={loading} />
      <div className="row">
        <div className="field">
          <label htmlFor="departure">Departure (your local time)</label>
          <input id="departure" type="datetime-local" value={departure} disabled={loading}
                 onChange={(e) => setDeparture(e.target.value)} />
        </div>
        <div className="field narrow">
          <label htmlFor="load">Load (lb)</label>
          <input id="load" type="number" inputMode="numeric" min={0} max={120000} step={1000} value={load}
                 disabled={loading} onChange={(e) => setLoad(e.target.value)} />
        </div>
      </div>
      <fieldset className="field" disabled={loading}>
        <legend>Weather checkpoint every</legend>
        <div className="segmented">
          {INTERVALS.map((n) => (
            <label key={n} className={interval === n ? 'on' : ''}>
              <input type="radio" name="interval" checked={interval === n} onChange={() => setInterval(n)} />
              {n} miles
            </label>
          ))}
        </div>
      </fieldset>
      {problem && <p className="problem" role="alert">{problem}</p>}
      <button type="submit" className="primary" disabled={loading}>
        {loading ? 'Checking routes and weather…' : 'Find the safest route'}
      </button>
    </form>
  )
}
