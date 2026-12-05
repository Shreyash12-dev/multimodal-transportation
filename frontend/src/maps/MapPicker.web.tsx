// "Pick on map" in the browser: Leaflet with the same tiles (react-native-maps has no web version).
import type L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import { useEffect, useRef, type ComponentRef } from 'react';
import { View } from 'react-native';

import { MAP_TILE_URL } from '@/api/config';
import { radius, size, useTheme } from '@/theme';

import { loadLeaflet } from './loadLeaflet';
import { MapAttribution } from './MapAttribution';
import type { MapPickerProps } from './MapPicker';

export function MapPicker({ center, pin, onPick }: MapPickerProps) {
  const { colors } = useTheme();
  const host = useRef<ComponentRef<typeof View>>(null);
  const map = useRef<L.Map | null>(null);
  const marker = useRef<L.CircleMarker | null>(null);
  const pick = useRef(onPick);
  const first = useRef(center);

  useEffect(() => {
    pick.current = onPick;
  }, [onPick]);

  useEffect(() => {
    // On web a View is a DOM element.
    const element = host.current as unknown as HTMLElement | null;
    if (!element) return undefined;
    const instance = loadLeaflet().map(element, { attributionControl: false }).setView(
      [first.current.lat, first.current.lon],
      14,
    );
    loadLeaflet().tileLayer(MAP_TILE_URL, { maxZoom: 19 }).addTo(instance);
    instance.on('click', (event: L.LeafletMouseEvent) =>
      pick.current({ lat: event.latlng.lat, lon: event.latlng.lng }),
    );
    map.current = instance;
    return () => {
      instance.remove();
      map.current = null;
      marker.current = null;
    };
  }, []);

  useEffect(() => {
    if (!map.current) return;
    marker.current?.remove();
    marker.current = pin
      ? loadLeaflet()
          .circleMarker([pin.lat, pin.lon], {
          radius: 10,
          color: colors.primary,
          fillColor: colors.primary,
          fillOpacity: 0.8,
        }).addTo(map.current)
      : null;
  }, [pin, colors.primary]);

  return (
    <View style={{ flex: 1, minHeight: size.map, borderRadius: radius.card, overflow: 'hidden' }}>
      <View ref={host} testID="map" style={{ flex: 1, minHeight: size.map, zIndex: 0 }} />
      <MapAttribution />
    </View>
  );
}
