// The bottom tabs after login: Plan, Trips, Profile.
import { useQuery } from '@tanstack/react-query';
import { Tabs } from 'expo-router';
import { useEffect } from 'react';
import { useTranslation } from 'react-i18next';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { getPreferences } from '@/api/user';
import { Icon, type IconName } from '@/components/ui';
import { usePrefs } from '@/store/prefs';
import { useSession } from '@/store/session';
import { useTheme } from '@/theme';
import { fontFamily } from '@/theme/fonts';

export default function TabsLayout() {
  const { t } = useTranslation();
  const { colors } = useTheme();
  const userId = useSession((s) => s.session?.userId);
  const insets = useSafeAreaInsets();

  // Keep the phone's copy of the saved defaults in step with the account.
  const saved = useQuery({
    queryKey: ['preferences', userId],
    queryFn: getPreferences,
    enabled: userId !== undefined,
  });
  useEffect(() => {
    if (saved.data) usePrefs.getState().applyServer(saved.data);
  }, [saved.data]);

  const tab = (title: string, icon: IconName) => ({
    title,
    // Noto's Devanagari marks need the taller line.
    tabBarLabelStyle: { fontFamily: fontFamily(title, 'semibold'), fontSize: 12, lineHeight: 18 },
    tabBarIcon: ({ color }: { color: unknown }) => <Icon name={icon} size={24} color={color as string} />,
  });

  return (
    <Tabs
      screenOptions={{
        headerShown: false,
        tabBarActiveTintColor: colors.primary,
        tabBarInactiveTintColor: colors.textMuted,
        tabBarStyle: { height: 66 + insets.bottom, paddingTop: 4, paddingBottom: 6 + insets.bottom },
      }}
    >
      <Tabs.Screen name="(plan)" options={tab(t('tabs.plan'), 'navigate')} />
      <Tabs.Screen name="trips/index" options={tab(t('tabs.trips'), 'ticket')} />
      <Tabs.Screen name="profile" options={tab(t('tabs.profile'), 'person-circle')} />
    </Tabs>
  );
}
