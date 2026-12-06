import {
  LngLatBounds,
  Map as MapLibreMap,
  Marker,
  NavigationControl,
  Popup,
  setWorkerUrl,
  type GeoJSONSource,
  type MapLayerMouseEvent,
} from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url'
import { useEffect, useRef, useState } from 'react'
import { formatDateTime } from '../format'
import { levelColor, ROUTE_COLORS } from '../risk'
import type { Heatmap, PlanResult } from '../types'

// MapLibre 6 looks for its worker file through a path bundlers cannot see, so Vite bundles the worker and we pass the URL.
setWorkerUrl(workerUrl)

// Free basemap that needs no API key.
const STYLE = 'https://tiles.openfreemap.org/styles/liberty'
const EMPTY: GeoJSON.FeatureCollection = { type: 'FeatureCollection', features: [] }

interface Props {
  result: PlanResult | null
  selectedId: string
  onSelectRoute: (id: string) => void
  heatVisible: boolean
  heatHour: number
}

/** Builds the heatmap points for one forecast hour. Only the data changes while the slider moves. */
function heatData(heat: Heatmap, hour: number): GeoJSON.FeatureCollection {
  return {
    type: 'FeatureCollection',
    features: heat.points.map(([lat, lng], i) => ({
      type: 'Feature',
      properties: { level: Math.max(heat.levels[i][hour], 0) },
      geometry: { type: 'Point', coordinates: [lng, lat] },
    })),
  }
}

function addLayers(map: MapLibreMap) {
  map.addSource('heat', { type: 'geojson', data: EMPTY })
  map.addSource('routes', { type: 'geojson', data: EMPTY })
  map.addSource('checkpoints', { type: 'geojson', data: EMPTY })

  // Risk heatmap: weight grows with the risk level, colour ramps green -> yellow -> orange -> red -> purple.
  map.addLayer({
    id: 'heat',
    type: 'heatmap',
    source: 'heat',
    paint: {
      'heatmap-weight': ['interpolate', ['linear'], ['get', 'level'], 0, 0.05, 1, 0.3, 2, 0.55, 3, 0.8, 4, 1],
      'heatmap-intensity': 0.9,
      'heatmap-radius': ['interpolate', ['exponential', 2], ['zoom'], 3, 22, 5, 48, 7, 130, 9, 300],
      'heatmap-opacity': 0.75,
      'heatmap-color': [
        'interpolate', ['linear'], ['heatmap-density'],
        0, 'rgba(46,158,91,0)', 0.12, 'rgba(46,158,91,0.55)', 0.3, 'rgba(224,180,0,0.7)',
        0.55, 'rgba(240,140,0,0.8)', 0.8, 'rgba(217,56,47,0.88)', 1, 'rgba(91,26,107,0.92)',
      ],
    },
  })
  map.addLayer({
    id: 'route-casing', type: 'line', source: 'routes',
    layout: { 'line-cap': 'round', 'line-join': 'round', 'line-sort-key': 0 },
    paint: { 'line-color': '#ffffff', 'line-width': 8, 'line-opacity': 0.9 },
  })
  map.addLayer({
    id: 'route-line', type: 'line', source: 'routes',
    layout: { 'line-cap': 'round', 'line-join': 'round', 'line-sort-key': 0 },
    paint: { 'line-color': ['get', 'color'], 'line-width': 4 },
  })
  map.addLayer({
    id: 'checkpoints', type: 'circle', source: 'checkpoints',
    paint: { 'circle-color': ['get', 'color'], 'circle-radius': 6, 'circle-stroke-color': '#ffffff', 'circle-stroke-width': 2 },
  })
}

function selection(id: string) {
  const selected = ['==', ['get', 'id'], id]
  return {
    sort: ['case', selected, 2, ['get', 'recommended'], 1, 0],
    width: ['case', selected, 7, ['get', 'recommended'], 5, 3.5],
    casing: ['case', selected, 11, ['get', 'recommended'], 8, 6],
    opacity: ['case', selected, 1, 0.6],
    radius: ['case', ['==', ['get', 'routeId'], id], 7, 4],
    cpOpacity: ['case', ['==', ['get', 'routeId'], id], 1, 0.55],
  }
}

function popupContent(result: PlanResult, routeId: string, number: number): HTMLElement {
  const route = result.routes.find((r) => r.id === routeId)!
  const cp = route.checkpoints.find((c) => c.number === number)!
  const box = document.createElement('div')
  box.className = 'popup'
  const line = (text: string, className = '') => {
    const p = document.createElement('p')
    p.textContent = text
    if (className) p.className = className
    box.appendChild(p)
  }
  line(`Route ${routeId} · ${cp.is_destination ? 'Destination' : `Checkpoint ${cp.number}`} · mile ${cp.mile}`, 'title')
  line(`ETA ${formatDateTime(cp.eta)}`)
  if (cp.forecast_available) {
    const badge = document.createElement('p')
    badge.className = 'level'
    badge.textContent = cp.level_name
    badge.style.background = levelColor(cp.level)
    box.appendChild(badge)
    line(`Wind ${cp.wind_mph} mph · Rain ${cp.rain_in_hr} in/hr · Snow ${cp.snow_in_hr} in/hr`)
    if (cp.load_adjusted) line('Raised by the load rules for this load weight.', 'note')
  } else {
    line('No forecast for this time yet (beyond the forecast range).', 'note')
  }
  return box
}

export function MapView({ result, selectedId, onSelectRoute, heatVisible, heatHour }: Props) {
  const container = useRef<HTMLDivElement>(null)
  const mapRef = useRef<MapLibreMap | null>(null)
  const pins = useRef<Marker[]>([])
  const resultRef = useRef(result)
  const onSelectRef = useRef(onSelectRoute)
  const selectedRef = useRef(selectedId)
  const [ready, setReady] = useState(false)
  resultRef.current = result
  onSelectRef.current = onSelectRoute
  selectedRef.current = selectedId

  // Create the map once. Everything after this only updates data and paint properties.
  useEffect(() => {
    const map = new MapLibreMap({ container: container.current!, style: STYLE, center: [-96, 38.5], zoom: 3.4 })
    map.addControl(new NavigationControl({ showCompass: false }), 'top-left')
    map.on('load', () => {
      addLayers(map)
      map.on('click', 'route-line', (e: MapLayerMouseEvent) => {
        const id = e.features?.[0]?.properties?.id
        if (id) onSelectRef.current(id)
      })
      map.on('click', 'checkpoints', (e: MapLayerMouseEvent) => {
        const current = resultRef.current
        if (!current || !e.features?.length) return
        // Routes that share a road share checkpoint spots: prefer the route that is in focus.
        const feature = e.features.find((f) => f.properties?.routeId === selectedRef.current) ?? e.features[0]
        const p = feature.properties
        new Popup({ offset: 10, maxWidth: '280px' })
          .setLngLat((feature.geometry as GeoJSON.Point).coordinates as [number, number])
          .setDOMContent(popupContent(current, p.routeId, p.number))
          .addTo(map)
      })
      for (const layer of ['route-line', 'checkpoints']) {
        map.on('mouseenter', layer, () => (map.getCanvas().style.cursor = 'pointer'))
        map.on('mouseleave', layer, () => (map.getCanvas().style.cursor = ''))
      }
      setReady(true)
    })
    mapRef.current = map
    if (import.meta.env.DEV) (window as unknown as { __map: MapLibreMap }).__map = map // handy for manual checks in dev only
    return () => {
      setReady(false)
      map.remove()
      mapRef.current = null
    }
  }, [])

  // New result: replace the data in the existing sources and fit the view.
  useEffect(() => {
    const map = mapRef.current
    if (!map || !ready) return
    pins.current.forEach((m) => m.remove())
    pins.current = []
    const routes = map.getSource('routes') as GeoJSONSource
    const checkpoints = map.getSource('checkpoints') as GeoJSONSource
    if (!result) {
      routes.setData(EMPTY)
      checkpoints.setData(EMPTY)
      ;(map.getSource('heat') as GeoJSONSource).setData(EMPTY)
      return
    }
    routes.setData({
      type: 'FeatureCollection',
      features: result.routes.map((r) => ({
        type: 'Feature',
        properties: { id: r.id, recommended: r.recommended, color: ROUTE_COLORS[r.id] },
        geometry: r.geometry,
      })),
    })
    checkpoints.setData({
      type: 'FeatureCollection',
      features: result.routes.flatMap((r) =>
        r.checkpoints.map((c) => ({
          type: 'Feature' as const,
          properties: { routeId: r.id, number: c.number, color: levelColor(c.level) },
          geometry: { type: 'Point' as const, coordinates: [c.lng, c.lat] },
        })),
      ),
    })
    const bounds = new LngLatBounds()
    result.routes.forEach((r) => r.geometry.coordinates.forEach((c) => bounds.extend(c)))
    map.fitBounds(bounds, { padding: 60, duration: 800 })
    for (const [place, letter] of [[result.request.origin, 'A'], [result.request.destination, 'B']] as const) {
      const el = document.createElement('div')
      el.className = `pin pin-${letter}`
      el.textContent = letter
      pins.current.push(new Marker({ element: el }).setLngLat([place.lng, place.lat]).addTo(map))
    }
  }, [result, ready])

  // Focus a route: only paint and layout properties change.
  useEffect(() => {
    const map = mapRef.current
    if (!map || !ready) return
    const s = selection(selectedId)
    for (const layer of ['route-line', 'route-casing']) map.setLayoutProperty(layer, 'line-sort-key', s.sort as never)
    map.setPaintProperty('route-line', 'line-width', s.width as never)
    map.setPaintProperty('route-line', 'line-opacity', s.opacity as never)
    map.setPaintProperty('route-casing', 'line-width', s.casing as never)
    map.setPaintProperty('checkpoints', 'circle-radius', s.radius as never)
    map.setPaintProperty('checkpoints', 'circle-opacity', s.cpOpacity as never)
  }, [selectedId, ready, result])

  // Heatmap slider: swap the data of the existing source. No network call, no rebuild.
  useEffect(() => {
    const map = mapRef.current
    if (!map || !ready || !result) return
    ;(map.getSource('heat') as GeoJSONSource).setData(heatData(result.heatmap, heatHour))
  }, [result, heatHour, ready])

  useEffect(() => {
    const map = mapRef.current
    if (!map || !ready) return
    map.setLayoutProperty('heat', 'visibility', heatVisible ? 'visible' : 'none')
  }, [heatVisible, ready])

  return <div ref={container} className="map" />
}
