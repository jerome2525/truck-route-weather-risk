import { formatDateTime } from '../format'
import type { Heatmap } from '../types'

interface Props {
  heatmap: Heatmap
  visible: boolean
  hour: number
  onVisible: (visible: boolean) => void
  onHour: (hour: number) => void
}

/** Heatmap toggle and 0-48 h slider. The data for every hour is already in the browser: moving it makes no request. */
export function HeatControls({ heatmap, visible, hour, onVisible, onHour }: Props) {
  const max = heatmap.hours - 1
  return (
    <div className="heat-controls">
      <label className="toggle">
        <input type="checkbox" checked={visible} onChange={(e) => onVisible(e.target.checked)} />
        Weather heatmap
      </label>
      <input
        type="range"
        min={0}
        max={max}
        step={1}
        value={hour}
        disabled={!visible}
        onChange={(e) => onHour(Number(e.target.value))}
        aria-label="Forecast hours after departure"
      />
      <div className="heat-time">
        <b>{hour === 0 ? 'At departure' : `+${hour} h`}</b>
        <span>{formatDateTime(Date.parse(heatmap.start_time) + hour * 3600_000)}</span>
      </div>
    </div>
  )
}
