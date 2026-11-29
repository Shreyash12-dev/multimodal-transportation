import { Stack } from 'expo-router';

import { useScreenOptions } from '@/hooks/useScreenOptions';

export const unstable_settings = { anchor: 'plan/index' };

export default function PlanStack() {
  return <Stack screenOptions={useScreenOptions('slide_from_right')} />;
}
