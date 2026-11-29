// Location, microphone and notification permission, in one shape.
import { isRunningInExpoGo } from 'expo';
import { getRecordingPermissionsAsync, requestRecordingPermissionsAsync } from 'expo-audio';
import * as Location from 'expo-location';
import { Platform } from 'react-native';

import i18n from '@/i18n';

export type PermissionKind = 'location' | 'microphone' | 'notifications';
export type PermissionState = 'granted' | 'denied' | 'undetermined' | 'unavailable';

interface Response {
  granted: boolean;
  status: string;
  canAskAgain?: boolean;
}

type Notifications = typeof import('expo-notifications');

/** Android shows notifications through a channel, and asks for permission only once one exists. */
export async function ensureNotificationChannel(api: Notifications): Promise<void> {
  if (Platform.OS !== 'android') return;
  await api.setNotificationChannelAsync('default', {
    name: i18n.t('push.channel'),
    importance: api.AndroidImportance.HIGH,
  });
}

const toState = (r: Response): PermissionState => {
  if (r.granted) return 'granted';
  return r.status === 'denied' || r.canAskAgain === false ? 'denied' : 'undetermined';
};

async function notifications(ask: boolean): Promise<PermissionState> {
  if (Platform.OS === 'web') {
    const api = (globalThis as { Notification?: typeof Notification }).Notification;
    if (!api) return 'unavailable';
    const value = ask ? await api.requestPermission() : api.permission;
    return value === 'default' ? 'undetermined' : value;
  }
  // Expo Go on Android has no push notifications (removed in SDK 53); they need a development build.
  if (Platform.OS === 'android' && isRunningInExpoGo()) return 'unavailable';
  // Loaded here so Expo Go on Android never loads the module.
  // eslint-disable-next-line @typescript-eslint/no-require-imports
  const api = require('expo-notifications') as Notifications;
  if (ask) await ensureNotificationChannel(api);
  const response = ask ? await api.requestPermissionsAsync() : await api.getPermissionsAsync();
  return toState(response);
}

/**
 * The browser's own answer, without prompting. (expo-audio's web "get" opens the microphone prompt when
 * nothing has been decided, which would ask on app start.)
 */
async function webMicrophone(): Promise<PermissionState> {
  try {
    const status = await navigator.permissions.query({ name: 'microphone' as PermissionName });
    return status.state === 'prompt' ? 'undetermined' : status.state;
  } catch {
    return 'undetermined'; // a browser that cannot tell: ask when it is needed
  }
}

async function run(kind: PermissionKind, ask: boolean): Promise<PermissionState> {
  try {
    if (kind === 'location') {
      return toState(
        ask
          ? await Location.requestForegroundPermissionsAsync()
          : await Location.getForegroundPermissionsAsync(),
      );
    }
    if (kind === 'microphone') {
      if (Platform.OS === 'web' && !ask) return await webMicrophone();
      return toState(ask ? await requestRecordingPermissionsAsync() : await getRecordingPermissionsAsync());
    }
    return await notifications(ask);
  } catch {
    return 'unavailable';
  }
}

export const getPermission = (kind: PermissionKind) => run(kind, false);
export const requestPermission = (kind: PermissionKind) => run(kind, true);
