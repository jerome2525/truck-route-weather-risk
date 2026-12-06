/** Risk levels: 0 Low, 1 Moderate, 2 High, 3 Severe, 4 No Travel (same numbers as the backend). */

export const LEVELS = [
  { name: 'Low', color: '#2e9e5b' },
  { name: 'Moderate', color: '#e0b400' },
  { name: 'High', color: '#f08c00' },
  { name: 'Severe', color: '#d9382f' },
  { name: 'No Travel', color: '#5b1a6b' },
] as const

export const NO_FORECAST_COLOR = '#9aa3ad'

export function levelColor(level: number | null): string {
  return level === null || level < 0 ? NO_FORECAST_COLOR : LEVELS[level].color
}

export const ROUTE_COLORS: Record<string, string> = { A: '#2563eb', B: '#0e7490', C: '#7c3aed' }
