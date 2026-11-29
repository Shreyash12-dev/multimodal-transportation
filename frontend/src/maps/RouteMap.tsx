// A journey on the map, on a phone: react-native-maps with an OpenStreetMap tile layer (as MapPicker).
import { Fragment } from 'react';
import { Platform, StyleSheet, View } from 'react-native';
import MapView, { Marker, Polyline, UrlTile, type Region } from 'react-native-maps';

import { MAP_TILE_URL } from '@/api/config';
import { mapLine } from '@/theme';
import type { LatLon } from '@/types';
import { allPoints, type RouteGeometry } from '@/utils/route_geometry';

import { lineStyle, MAP_COLORS } from './lineStyle';
import { MapAttribution } from './MapAttribution';

export interface RouteMapProps {
  geometry: RouteGeometry;
  startLabel: string;
  endLabel: string;
}

const coordinate = (p: LatLon) => ({ latitude: p.lat, longitude: p.lon });

/** A view that holds every point, with some room around it. */
export function regionOf(points: LatLon[]): Region | undefined {
  if (points.length === 0) return undefined;
  const lats = points.map((p) => p.lat);
  const lons = points.map((p) => p.lon);
  const [south, north] = [Math.min(...lats), Math.max(...lats)];
  const [west, east] = [Math.min(...lons), Math.max(...lons)];
  const span = (from: number, to: number) => Math.max((to - from) * (1 + mapLine.padding), mapLine.minSpan);
  return {
    latitude: (south + north) / 2,
    longitude: (west + east) / 2,
    latitudeDelta: span(south, north),
    longitudeDelta: span(west, east),
  };
}

export function RouteMap({ geometry, startLabel, endLabel }: RouteMapProps) {
  const dot = {
    width: mapLine.stop * 2,
    height: mapLine.stop * 2,
    borderRadius: mapLine.stop,
    borderWidth: mapLine.ring,
    borderColor: MAP_COLORS.primary,
    backgroundColor: MAP_COLORS.surface,
  };
  return (
    <View style={{ flex: 1 }}>
      <MapView
        testID="route-map"
        style={StyleSheet.absoluteFill}
        initialRegion={regionOf(allPoints(geometry))}
        // "none" hides the base map so only the OSM tiles show (Android); iOS replaces it below.
        mapType={Platform.OS === 'android' ? 'none' : 'standard'}
        toolbarEnabled={false}
      >
        <UrlTile urlTemplate={MAP_TILE_URL} maximumZ={19} shouldReplaceMapContent />
        {geometry.lines.map((line) => {
          const style = lineStyle(line);
          const points = line.points.map(coordinate);
          return (
            <Fragment key={line.id}>
              {style.casing ? (
                <Polyline coordinates={points} strokeColor={style.casing} strokeWidth={mapLine.casing} />
              ) : null}
              <Polyline
                coordinates={points}
                strokeColor={style.color}
                strokeWidth={mapLine.width}
                lineDashPattern={style.dashed ? [...mapLine.dash] : undefined}
              />
            </Fragment>
          );
        })}
        {geometry.stops.map((stop) => (
          <Marker
            key={`${stop.lat},${stop.lon}`}
            coordinate={coordinate(stop)}
            title={stop.name}
            anchor={{ x: 0.5, y: 0.5 }}
            tracksViewChanges={false}
          >
            <View style={dot} />
          </Marker>
        ))}
        {geometry.start ? (
          <Marker
            identifier="start"
            coordinate={coordinate(geometry.start)}
            title={startLabel}
            pinColor={MAP_COLORS.primary}
          />
        ) : null}
        {geometry.end ? (
          <Marker
            identifier="destination"
            coordinate={coordinate(geometry.end)}
            title={endLabel}
            pinColor={MAP_COLORS.secondary}
          />
        ) : null}
      </MapView>
      <MapAttribution />
    </View>
  );
}
