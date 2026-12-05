// A journey on the map, in the browser: Leaflet with the same tiles (react-native-maps has no web version).
import type L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import { useEffect, useRef, type ComponentRef } from 'react';
import { View } from 'react-native';

import { MAP_TILE_URL } from '@/api/config';
import { mapLine, spacing } from '@/theme';
import type { LatLon } from '@/types';
import { allPoints } from '@/utils/route_geometry';

import { lineStyle, MAP_COLORS } from './lineStyle';
import { loadLeaflet } from './loadLeaflet';
import { MapAttribution } from './MapAttribution';
import type { RouteMapProps } from './RouteMap';

const at = (p: LatLon): L.LatLngTuple => [p.lat, p.lon];

export function RouteMap({ geometry, startLabel, endLabel }: RouteMapProps) {
  const host = useRef<ComponentRef<typeof View>>(null);

  useEffect(() => {
    // On web a View is a DOM element.
    const element = host.current as unknown as HTMLElement | null;
    if (!element) return undefined;
    const leaflet = loadLeaflet();
    // The wheel scrolls the page; the buttons and a pinch zoom the map.
    const map = leaflet.map(element, { attributionControl: false, scrollWheelZoom: false });
    leaflet.tileLayer(MAP_TILE_URL, { maxZoom: 19 }).addTo(map);

    for (const line of geometry.lines) {
      const style = lineStyle(line);
      const points = line.points.map(at);
      if (style.casing) leaflet.polyline(points, { color: style.casing, weight: mapLine.casing }).addTo(map);
      leaflet.polyline(points, {
        color: style.color,
        weight: mapLine.width,
        dashArray: style.dashed ? mapLine.dash.join(' ') : undefined,
      }).addTo(map);
    }
    const point = (p: LatLon, options: L.CircleMarkerOptions, title: string) =>
      leaflet.circleMarker(at(p), { weight: mapLine.ring, fillOpacity: 1, ...options })
        .bindPopup(leaflet.popup({ closeButton: false }).setContent(document.createTextNode(title) as unknown as HTMLElement))
        .addTo(map);
    for (const stop of geometry.stops) {
      point(stop, { radius: mapLine.stop, color: MAP_COLORS.primary, fillColor: MAP_COLORS.surface }, stop.name);
    }
    if (geometry.start) {
      point(
        geometry.start,
        { radius: mapLine.end, color: MAP_COLORS.primary, fillColor: MAP_COLORS.surface },
        startLabel,
      );
    }
    if (geometry.end) {
      point(
        geometry.end,
        { radius: mapLine.end, color: MAP_COLORS.surface, fillColor: MAP_COLORS.secondary },
        endLabel,
      );
    }

    const shown = allPoints(geometry).map(at);
    if (shown.length > 0) map.fitBounds(leaflet.latLngBounds(shown), { padding: [spacing.xl, spacing.xl] });
    return () => {
      map.remove();
    };
  }, [geometry, startLabel, endLabel]);

  return (
    <View style={{ flex: 1 }}>
      <View ref={host} testID="route-map" style={{ flex: 1, zIndex: 0 }} />
      <MapAttribution />
    </View>
  );
}
