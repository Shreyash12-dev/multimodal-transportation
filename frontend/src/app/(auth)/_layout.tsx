import { Stack } from 'expo-router';

import { useScreenOptions } from '@/hooks/useScreenOptions';

export default function AuthLayout() {
  return <Stack screenOptions={useScreenOptions('slide_from_right')} />;
}
