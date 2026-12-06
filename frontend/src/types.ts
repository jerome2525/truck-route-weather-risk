/** Shapes of the Django API responses (see backend/planner/services/plan_service.py). */

export interface Place {
  label: string
  lat: number
  lng: number
}

export interface Checkpoint {
  number: number
  mile: number
  lat: number
  lng: number
  eta: string
  is_destination: boolean
  forecast_available: boolean
  level: number | null
  level_name: string
  wind_mph: number | null
  rain_in_hr: number | null
  snow_in_hr: number | null
  load_adjusted: boolean
}

export interface MilesByLevel {
  low: number
  moderate: number
  high: number
  severe: number
  no_travel: number
}

export interface Route {
  id: string
  via: string | null
  distance_miles: number
  duration_minutes: number
  arrival: string
  miles_by_level: MilesByLevel
  unknown_miles: number
  average_risk: number
  worst_level: number | null
  geometry: { type: 'LineString'; coordinates: [number, number][] }
  checkpoints: Checkpoint[]
  recommended: boolean
}

export interface Heatmap {
  start_time: string
  hours: number
  points: [number, number][] // [lat, lng]
  levels: number[][] // per point, per hour: 0-4, or -1 when there is no forecast
  level_names: string[]
}

export interface PlanResult {
  request: { origin: Place; destination: Place; departure: string; load_lb: number; interval_miles: number }
  routes: Route[]
  recommendation: { route_id: string; reason: string }
  heatmap: Heatmap
  warnings: string[]
  meta: { cached: boolean; elapsed_ms: number; timings_ms: Record<string, number>; weather_points: number }
}

export interface PlanRequest {
  origin: Place
  destination: Place
  departure: string // ISO 8601 (UTC)
  load_lb: number
  interval_miles: 10 | 25 | 50
}
