import { useEffect, useRef } from 'react'
import maplibregl from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'

// OSM-based vector style hosted by OpenFreeMap (no API key required).
// Falls back to MapLibre demotiles if the primary style is unreachable.
const PRIMARY_STYLE = 'https://tiles.openfreemap.org/styles/liberty'
const FALLBACK_STYLE = 'https://demotiles.maplibre.org/style.json'

const ROUTE_LINE_COLOR = '#1d4ed8'
const ROUTE_LINE_WIDTH = 5

const MARKER_COLORS = {
  current: '#2563eb',
  pickup: '#f59e0b',
  dropoff: '#dc2626',
}

/**
 * Renders the planned route on a MapLibre vector map. The component is a
 * pure presentation layer: it consumes the legs already resolved by the
 * planner and only paints the geometry.
 *
 * Backend polylines come as [lat, lng]; MapLibre expects [lng, lat], so all
 * coordinates are swapped at the boundary of this component.
 */
export default function RouteMap({ legs }) {
  const containerRef = useRef(null)
  const mapRef = useRef(null)
  const markersRef = useRef([])

  useEffect(() => {
    if (mapRef.current || !containerRef.current) return

    const map = new maplibregl.Map({
      container: containerRef.current,
      style: PRIMARY_STYLE,
      center: [-95, 38],
      zoom: 3.5,
      attributionControl: { compact: true },
    })

    map.on('error', (e) => {
      // Switch to the demo style if the primary tiles fail to load.
      if (e?.error?.status >= 400 && map.getStyle()?.sprite?.includes('openfreemap')) {
        map.setStyle(FALLBACK_STYLE)
      }
    })

    map.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'top-right')
    map.addControl(new maplibregl.ScaleControl({ unit: 'imperial' }), 'bottom-left')

    mapRef.current = map

    return () => {
      markersRef.current.forEach((m) => m.remove())
      markersRef.current = []
      map.remove()
      mapRef.current = null
    }
  }, [])

  useEffect(() => {
    const map = mapRef.current
    if (!map || !legs || legs.length === 0) return

    const apply = () => {
      // Clear previous markers.
      markersRef.current.forEach((m) => m.remove())
      markersRef.current = []

      // Build the line geometry from leg polylines.
      const coordinates = []
      legs.forEach((leg, idx) => {
        const points = (leg.polyline || []).map(([lat, lng]) => [lng, lat])
        if (idx === 0) {
          coordinates.push(...points)
        } else {
          // Skip first point of subsequent legs to avoid duplication.
          coordinates.push(...points.slice(1))
        }
      })

      if (coordinates.length === 0) return

      const geojson = {
        type: 'Feature',
        geometry: { type: 'LineString', coordinates },
        properties: {},
      }

      if (map.getLayer('route-casing')) map.removeLayer('route-casing')
      if (map.getLayer('route-line')) map.removeLayer('route-line')
      if (map.getSource('route')) map.removeSource('route')

      map.addSource('route', { type: 'geojson', data: geojson })

      // White casing under the line for contrast on busy basemaps.
      map.addLayer({
        id: 'route-casing',
        type: 'line',
        source: 'route',
        layout: { 'line-cap': 'round', 'line-join': 'round' },
        paint: {
          'line-color': '#ffffff',
          'line-width': ROUTE_LINE_WIDTH + 4,
          'line-opacity': 0.9,
        },
      })
      map.addLayer({
        id: 'route-line',
        type: 'line',
        source: 'route',
        layout: { 'line-cap': 'round', 'line-join': 'round' },
        paint: {
          'line-color': ROUTE_LINE_COLOR,
          'line-width': ROUTE_LINE_WIDTH,
          'line-opacity': 0.95,
        },
      })

      // Markers: current (start of leg 0), pickup (end of leg 0), dropoff
      // (end of leg 1). Use the planner's leg endpoints so labels match
      // the daily-log remarks exactly.
      const placeMarker = (loc, kind, title) => {
        if (loc?.latitude == null || loc?.longitude == null) return
        const popup = new maplibregl.Popup({ offset: 14, closeButton: false })
          .setHTML(
            `<div style="font:13px Arial,sans-serif;color:#1a4b9c;">
               <strong>${title}</strong><br/>${loc.short_label || loc.label || ''}
             </div>`,
          )
        const marker = new maplibregl.Marker({ color: MARKER_COLORS[kind] })
          .setLngLat([loc.longitude, loc.latitude])
          .setPopup(popup)
          .addTo(map)
        markersRef.current.push(marker)
      }
      placeMarker(legs[0].from, 'current', 'Current')
      placeMarker(legs[0].to, 'pickup', 'Pickup')
      if (legs.length > 1) placeMarker(legs[legs.length - 1].to, 'dropoff', 'Dropoff')

      // Fit camera to the full route with padding.
      const bounds = coordinates.reduce(
        (b, coord) => b.extend(coord),
        new maplibregl.LngLatBounds(coordinates[0], coordinates[0]),
      )
      map.fitBounds(bounds, { padding: 60, duration: 600, maxZoom: 11 })
    }

    if (map.isStyleLoaded()) {
      apply()
    } else {
      map.once('load', apply)
    }
  }, [legs])

  return <div ref={containerRef} className="route-map-container" />
}
