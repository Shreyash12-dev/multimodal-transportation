import { Stack } from 'expo-router';
import { useTranslation } from 'react-i18next';

import { fontFamily } from '@/theme/fonts';

export const unstable_settings = { anchor: 'plan/index' };

export default function PlanStack() {
  const { t } = useTranslation();
  const screen = (title: string) => ({ title, headerTitleStyle: { fontFamily: fontFamily(title, 'semibold') } });
  return (
    <Stack>
      <Stack.Screen name="plan/index" options={screen(t('plan.title'))} />
      <Stack.Screen name="places" options={screen(t('places.search'))} />
      <Stack.Screen name="results" options={screen(t('results.title'))} />
    </Stack>
  );
}
