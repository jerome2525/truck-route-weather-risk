import { LEVELS, NO_FORECAST_COLOR } from '../risk'

export function Legend() {
  return (
    <div className="legend" aria-label="Risk legend">
      <h4>Weather risk</h4>
      {LEVELS.map((l) => (
        <div key={l.name}><i style={{ background: l.color }} />{l.name}</div>
      ))}
      <div><i style={{ background: NO_FORECAST_COLOR }} />No forecast</div>
      <p>Dots are checkpoints. On the heatmap, a stronger glow means higher risk.</p>
    </div>
  )
}
