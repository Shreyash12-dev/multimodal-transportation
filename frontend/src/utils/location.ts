import * as Location from 'expo-location';

import type { LatLon } from '@/types';

const WAIT_MS = 8000;

/** The current position, the last known one if a fix is slow, or null (no permission, no signal). */
export async function currentPoint(): Promise<LatLon | null> {
  try {
    const permission = await Location.getForegroundPermissionsAsync();
    if (!permission.granted) return null;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const fix = await Promise.race([
      Location.getCurrentPositionAsync({ accuracy: Location.Accuracy.Balanced }),
      new Promise<null>((resolve) => {
        timer = setTimeout(() => resolve(null), WAIT_MS);
      }),
    ]).finally(() => clearTimeout(timer));
    const position = fix ?? (await Location.getLastKnownPositionAsync());
    return position ? { lat: position.coords.latitude, lon: position.coords.longitude } : null;
  } catch {
    return null;
  }
}
