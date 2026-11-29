// Which supported city holds a point. The boxes come from GET /v1/config; the copies below (same values as
// app/utils/cities.py) are used only until it answers.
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
    bbox: { min_lat: 18.89, min_lon: 72.77, max_lat: 19.32, max_lon: 73.15 },
  },
  {
    city: 'nashik',
    name: 'Nashik',
    center: { lat: 19.9975, lon: 73.7898 },
    bbox: { min_lat: 19.92, min_lon: 73.68, max_lat: 20.08, max_lon: 73.9 },
  },
];

/** Where a trip starts when the phone's location is not available, per city (Pune: the acceptance demo). */
export const CITY_STARTS: Record<City, PlaceValue> = {
  pune: { name: 'Hinjewadi Phase 1', lat: 18.5913, lon: 73.7389 },
  mumbai: { name: 'Andheri Station', lat: 19.1197, lon: 72.8464 },
  nashik: { name: 'Nashik CBS', lat: 20.0, lon: 73.7808 },
};

export const FALLBACK_ORIGIN: PlaceValue = CITY_STARTS.pune;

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

/**
 * The city the user is working in: that of the first of these points which lies in one (give them in order of
 * importance: a chosen place, the phone's position, ...), else Pune.
 */
export function detectCity(
  points: (LatLon | null | undefined)[],
  cities: CityInfo[] = FALLBACK_CITIES,
): City {
  for (const point of points) {
    const city = point ? cityOf(point, cities) : null;
    if (city) return city;
  }
  return 'pune';
}
