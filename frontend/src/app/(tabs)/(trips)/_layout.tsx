// The Trips tab: history (S15), then ticket (S12), trip (S13) and feedback (S14) over it.
import { Stack } from 'expo-router';

import { useScreenOptions } from '@/hooks/useScreenOptions';

export const unstable_settings = { anchor: 'trips/index' };

export default function TripsStack() {
  return <Stack screenOptions={useScreenOptions('slide_from_right')} />;
}
