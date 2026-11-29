import type { ConfigContext, ExpoConfig } from 'expo/config';

// Expo CLI loads frontend/.env before reading this file, so plain names (no EXPO_PUBLIC_ prefix) work.
// Only the four values in `extra` reach the app. Never put secrets there: it ships inside the app.
export default ({ config }: ConfigContext): ExpoConfig => ({
  ...config,
  name: 'Travel Agent',
  slug: 'travel-app',
  version: '0.14.0',
  orientation: 'portrait',
  icon: './assets/icon.png',
  scheme: 'travelapp',
  userInterfaceStyle: 'automatic',
  android: {
    package: 'dev.travelagent.app',
    // Push (FCM) needs the Firebase app's google-services.json in a development or store build.
    ...(process.env.GOOGLE_SERVICES_FILE ? { googleServicesFile: process.env.GOOGLE_SERVICES_FILE } : {}),
    adaptiveIcon: {
      backgroundColor: '#F6F3EC',
      foregroundImage: './assets/android-icon-foreground.png',
      backgroundImage: './assets/android-icon-background.png',
      monochromeImage: './assets/android-icon-monochrome.png',
    },
  },
  ios: { bundleIdentifier: 'dev.travelagent.app' },
  web: { output: 'single', favicon: './assets/favicon.png' },
  plugins: [
    'expo-router',
    'expo-font',
    'expo-secure-store',
    ['expo-splash-screen', { backgroundColor: '#1F5C4A', image: './assets/splash-icon.png', imageWidth: 76 }],
    ['expo-location', { locationWhenInUsePermission: 'Your location is used as the start of your trip.' }],
    ['expo-audio', { microphonePermission: 'The microphone is used only while you record a request.' }],
    'expo-notifications',
  ],
  extra: {
    apiBaseUrl: process.env.API_BASE_URL ?? '',
    mapStyleUrl: process.env.MAP_STYLE_URL ?? '',
    sentryDsn: process.env.SENTRY_DSN ?? '',
    useMocks: (process.env.USE_MOCKS ?? '').toLowerCase() === 'true',
  },
});
