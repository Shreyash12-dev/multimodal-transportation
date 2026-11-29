// Which supported city holds a point. The boxes come from GET /v1/config; the copies below (same values as
// app/utils/geo.py) are used only until it answers.
import type { City, CityInfo, LatLon, PlaceValue } from '@/types';

export const FALLBACK_CITIES: CityInfo[] = [
  {
    city: 'pune',
    name: 'Pune',
    center: { lat: 18.5204, lon: 73.8567 },
    bbox: { min_lat: 18.4, min_lon: 73.7, max_lat: 18.7, max_lon: 74.05 },
  },
  {
    city: 'mumbai',
    name: 'Mumbai',
    center: { lat: 19.076, lon: 72.8777 },
    bbox: { min_lat: 18.89, min_lon: 72.77, max_lat: 19.3, max_lon: 73.13 },
  },
  {
    city: 'nashik',
    name: 'Nashik',
    center: { lat: 19.9975, lon: 73.7898 },
    bbox: { min_lat: 19.92, min_lon: 73.68, max_lat: 20.08, max_lon: 73.9 },
  },
];

/** Origin when the phone's location is not available (the acceptance demo origin). */
export const FALLBACK_ORIGIN: PlaceValue = { name: 'Hinjewadi Phase 1', lat: 18.5913, lon: 73.7389 };

export function cityOf(point: LatLon, cities: CityInfo[] = FALLBACK_CITIES): City | null {
  const hit = cities.find(
    ({ bbox }) =>
      point.lat >= bbox.min_lat &&
      point.lat <= bbox.max_lat &&
      point.lon >= bbox.min_lon &&
      point.lon <= bbox.max_lon,
  );
  return hit?.city ?? null;
}
