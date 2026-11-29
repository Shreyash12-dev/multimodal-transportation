// "Pick on map" on a phone: react-native-maps with an OpenStreetMap tile layer, so it runs in Expo Go.
// (MapLibre needs a development build.)
import { Platform, StyleSheet, View } from 'react-native';
import MapView, { Marker, UrlTile, type Region } from 'react-native-maps';

import { MAP_TILE_URL } from '@/api/config';
import { radius, size } from '@/theme';
import type { LatLon } from '@/types';

import { MapAttribution } from './MapAttribution';

export interface MapPickerProps {
  center: LatLon;
  pin: LatLon | null;
  onPick: (point: LatLon) => void;
}

const SPAN = 0.06;

export function MapPicker({ center, pin, onPick }: MapPickerProps) {
  const region: Region = {
    latitude: center.lat,
    longitude: center.lon,
    latitudeDelta: SPAN,
    longitudeDelta: SPAN,
  };
  return (
    <View style={{ flex: 1, minHeight: size.map, borderRadius: radius.card, overflow: 'hidden' }}>
      <MapView
        testID="map"
        style={StyleSheet.absoluteFill}
        initialRegion={region}
        // "none" hides the base map so only the OSM tiles show (Android); iOS replaces it below.
        mapType={Platform.OS === 'android' ? 'none' : 'standard'}
        toolbarEnabled={false}
        onPress={(event) =>
          onPick({ lat: event.nativeEvent.coordinate.latitude, lon: event.nativeEvent.coordinate.longitude })
        }
      >
        <UrlTile urlTemplate={MAP_TILE_URL} maximumZ={19} shouldReplaceMapContent />
        {pin ? <Marker coordinate={{ latitude: pin.lat, longitude: pin.lon }} /> : null}
      </MapView>
      <MapAttribution />
    </View>
  );
}
