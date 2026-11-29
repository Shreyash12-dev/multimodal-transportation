import { Stack } from 'expo-router';

import { useScreenOptions } from '@/hooks/useScreenOptions';

export const unstable_settings = { anchor: 'plan/index' };

export default function PlanStack() {
  const screen = useScreenOptions('slide_from_right');
  // S09 and S10 open as sheets over Results or Route detail but keep their own routes (Frontend Guide §3).
  const sheet = {
    ...useScreenOptions('fade'),
    presentation: 'transparentModal' as const,
    contentStyle: { backgroundColor: 'transparent' },
  };
  return (
    <Stack screenOptions={screen}>
      <Stack.Screen name="nextbus" options={sheet} />
      <Stack.Screen name="whatif" options={sheet} />
    </Stack>
  );
}
