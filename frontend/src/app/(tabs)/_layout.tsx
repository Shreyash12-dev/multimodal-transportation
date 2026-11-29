// The bottom tabs after login: Plan, Trips, Profile.
import { useQuery } from '@tanstack/react-query';
import { Tabs } from 'expo-router';
import { useEffect } from 'react';
import { useTranslation } from 'react-i18next';
import { useReducedMotion } from 'react-native-reanimated';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { getPreferences } from '@/api/user';
import { AppText, Icon, type IconName } from '@/components/ui';
import { usePushRegistration } from '@/hooks/usePush';
import { usePrefs } from '@/store/prefs';
import { useSession } from '@/store/session';
import { border, fontScale, size, spacing, useTheme } from '@/theme';

export default function TabsLayout() {
  const { t } = useTranslation();
  const { colors } = useTheme();
  const userId = useSession((s) => s.session?.userId);
  const insets = useSafeAreaInsets();
  const reduced = useReducedMotion();
  usePushRegistration();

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
    tabBarAccessibilityLabel: title,
    tabBarLabel: ({ color }: { color: unknown }) => (
      <AppText variant="caption" weight="semibold" color={color as string} maxFontSizeMultiplier={fontScale.compact} numberOfLines={1}>
        {title}
      </AppText>
    ),
    tabBarIcon: ({ color }: { color: unknown }) => <Icon name={icon} size={size.iconLg} color={color as string} />,
  });

  return (
    <Tabs
      screenOptions={{
        headerShown: false,
        animation: reduced ? 'none' : 'fade',
        tabBarActiveTintColor: colors.primary,
        tabBarInactiveTintColor: colors.textMuted,
        tabBarStyle: {
          height: size.tabBar + insets.bottom,
          paddingTop: spacing.xs,
          paddingBottom: spacing.xs + insets.bottom,
          backgroundColor: colors.surface,
          borderTopColor: colors.border,
          borderTopWidth: border.thin,
        },
      }}
    >
      <Tabs.Screen name="(plan)" options={tab(t('tabs.plan'), 'navigation-variant-outline')} />
      <Tabs.Screen name="(trips)" options={tab(t('tabs.trips'), 'ticket-confirmation-outline')} />
      <Tabs.Screen name="profile" options={tab(t('tabs.profile'), 'account-circle-outline')} />
    </Tabs>
  );
}
