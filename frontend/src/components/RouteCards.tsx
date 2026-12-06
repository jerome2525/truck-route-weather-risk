import { formatDateTime, formatDuration } from '../format'
import { LEVELS, ROUTE_COLORS } from '../risk'
import type { Route } from '../types'

interface Props {
  routes: Route[]
  selectedId: string
  onSelect: (id: string) => void
}

const KEYS = ['low', 'moderate', 'high', 'severe', 'no_travel'] as const

export function RouteCards({ routes, selectedId, onSelect }: Props) {
  return (
    <div className="cards">
      {routes.map((r) => {
        const known = KEYS.reduce((sum, k) => sum + r.miles_by_level[k], 0) || 1
        return (
          <button
            key={r.id}
            type="button"
            className={`card ${r.id === selectedId ? 'selected' : ''}`}
            style={{ borderLeftColor: ROUTE_COLORS[r.id] }}
            onClick={() => onSelect(r.id)}
            aria-pressed={r.id === selectedId}
          >
            <div className="card-head">
              <strong>Route {r.id}</strong>
              {r.recommended && <span className="badge">★ Recommended</span>}
              <span className="via">{r.via ? `via ${r.via}` : 'direct'}</span>
            </div>
            <div className="stats">
              <span><b>{Math.round(r.distance_miles).toLocaleString()}</b> mi</span>
              <span><b>{formatDuration(r.duration_minutes)}</b></span>
              <span>avg risk <b>{r.average_risk.toFixed(2)}</b> / 4</span>
            </div>
            <div className="arrival">Arrives {formatDateTime(r.arrival)}</div>
            <div className="bar" role="img" aria-label="Miles by risk level">
              {KEYS.map((k, i) =>
                r.miles_by_level[k] > 0 ? (
                  <span key={k} style={{ width: `${(r.miles_by_level[k] / known) * 100}%`, background: LEVELS[i].color }}
                        title={`${LEVELS[i].name}: ${r.miles_by_level[k]} mi`} />
                ) : null,
              )}
            </div>
            <ul className="miles">
              {KEYS.map((k, i) => (
                <li key={k} className={r.miles_by_level[k] === 0 ? 'zero' : ''}>
                  <i style={{ background: LEVELS[i].color }} />
                  {LEVELS[i].name} <b>{Math.round(r.miles_by_level[k])}</b> mi
                </li>
              ))}
            </ul>
            {r.unknown_miles > 0 && (
              <div className="unknown">{Math.round(r.unknown_miles)} mi arrive after the forecast ends (not scored)</div>
            )}
          </button>
        )
      })}
    </div>
  )
}
