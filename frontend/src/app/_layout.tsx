// Providers and the auth gate: the auth stack (S01-S04) until signed in and set up, then the three tabs.
import '@/i18n';

import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { useFonts } from 'expo-font';
import { DarkTheme, DefaultTheme, Stack, ThemeProvider } from 'expo-router';
import * as SplashScreen from 'expo-splash-screen';
import { StatusBar } from 'expo-status-bar';
import { useEffect, useState } from 'react';
import { View } from 'react-native';
import { SafeAreaProvider } from 'react-native-safe-area-context';

import { shouldRetry } from '@/api/client';
import { WEB_DEMO } from '@/api/config';
import { DemoBanner } from '@/components/DemoBanner';
import { ToastHost } from '@/components/ui';
import { watchAppFocus, watchNetwork } from '@/hooks/useOnline';
import { useScreenOptions } from '@/hooks/useScreenOptions';
import { usePrefs } from '@/store/prefs';
import { useSession } from '@/store/session';
import { useTrips } from '@/store/trips';
import { FONT_FILES, useTheme } from '@/theme';

void SplashScreen.preventAutoHideAsync();
watchNetwork();
watchAppFocus();

export default function RootLayout() {
  const [client] = useState(
    () => new QueryClient({ defaultOptions: { queries: { retry: shouldRetry } } }),
  );
  const [fontsLoaded, fontError] = useFonts(FONT_FILES);
  const session = useSession((s) => s.session);
  const sessionReady = useSession((s) => s.hydrated);
  const prefsReady = usePrefs((s) => s.hydrated);
  const tripsReady = useTrips((s) => s.hydrated);
  const setupUserId = usePrefs((s) => s.setupUserId);
  const { colors, dark } = useTheme();
  const screenOptions = useScreenOptions('fade');

  useEffect(() => {
    void useSession.getState().hydrate();
  }, []);

  // A missing font must not keep the app on the splash screen: the system font is used instead.
  const ready = (fontsLoaded || fontError !== null) && sessionReady && prefsReady && tripsReady;
  useEffect(() => {
    if (ready) void SplashScreen.hideAsync();
  }, [ready]);

  // Signing out drops everything fetched for that user.
  const signedIn = session !== null;
  useEffect(() => {
    if (!signedIn) {
      client.removeQueries({ predicate: (q) => q.queryKey[0] !== 'config' && q.queryKey[0] !== 'permission' });
    }
  }, [client, signedIn]);

  if (!ready) return null;

  const inApp = signedIn && setupUserId === session.userId;
  const base = dark ? DarkTheme : DefaultTheme;
  const navigation = {
    ...base,
    colors: {
      ...base.colors,
      primary: colors.primary,
      background: colors.background,
      card: colors.surface,
      text: colors.text,
      border: colors.border,
      notification: colors.secondary,
    },
  };

  return (
    <SafeAreaProvider>
      <QueryClientProvider client={client}>
        <ThemeProvider value={navigation}>
          <StatusBar style="auto" />
          {WEB_DEMO ? <DemoBanner /> : null}
          <View style={{ flex: 1 }}>
            <Stack screenOptions={screenOptions}>
              <Stack.Screen name="index" />
              <Stack.Protected guard={!inApp}>
                <Stack.Screen name="(auth)" />
              </Stack.Protected>
              <Stack.Protected guard={inApp}>
                <Stack.Screen name="(tabs)" />
              </Stack.Protected>
            </Stack>
          </View>
          <ToastHost />
        </ThemeProvider>
      </QueryClientProvider>
    </SafeAreaProvider>
  );
}
