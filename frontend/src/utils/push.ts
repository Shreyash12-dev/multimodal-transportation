// Delay alerts as push notifications (Frontend Guide §2: FCM). Push is optional everywhere: when it cannot
// work, that is logged and the trip screen's 30-second polling carries the alerts.
import { isRunningInExpoGo } from 'expo';
import { Platform } from 'react-native';

import { registerDeviceToken } from '@/api/user';

import { ensureNotificationChannel, getPermission } from './permissions';

/** ok = this build can receive FCM pushes (an Android development or store build). */
export type PushSupport = 'ok' | 'web' | 'expo-go' | 'ios';

export type PushResult =
  | 'registered'
  | 'denied' // no permission (yet)
  | 'unsupported' // this build cannot receive pushes
  | 'unavailable'; // it could, but Firebase is not set up or the server could not be told

export function pushSupport(): PushSupport {
  if (Platform.OS === 'web') return 'web';
  if (isRunningInExpoGo()) return 'expo-go';
  // The backend sends through FCM; on iPhone that needs the Firebase iOS SDK, which is not set up.
  if (Platform.OS !== 'android') return 'ios';
  return 'ok';
}

type Notifications = typeof import('expo-notifications');

/** Loaded only where it works: Expo Go on Android must never load the module. */
function notifications(): Notifications {
  // eslint-disable-next-line @typescript-eslint/no-require-imports
  return require('expo-notifications') as Notifications;
}

/** Ask the system for this device's FCM token and give it to the backend. Never throws, never prompts. */
export async function registerPush(): Promise<PushResult> {
  const support = pushSupport();
  if (support !== 'ok') {
    console.info(`push: not available (${support}); alerts are checked while the trip screen is open`);
    return 'unsupported';
  }
  if ((await getPermission('notifications')) !== 'granted') return 'denied';
  try {
    await ensureNotificationChannel(notifications());
    const token = await notifications().getDevicePushTokenAsync();
    await registerDeviceToken(String(token.data), 'android');
    return 'registered';
  } catch (error) {
    // Typically "Default FirebaseApp is not initialized": no google-services.json in this build.
    const reason = error instanceof Error ? error.message : String(error);
    console.info(`push: not set up (${reason}); alerts are checked while the trip screen is open`);
    return 'unavailable';
  }
}

/** Log out: the phone stops receiving this account's pushes. */
export async function unregisterPush(): Promise<void> {
  if (pushSupport() !== 'ok') return;
  try {
    await notifications().unregisterForNotificationsAsync();
  } catch {
    // not registered, or no Firebase: nothing to undo
  }
}

const bookingOf = (data: unknown): string | null => {
  const id = (data as { booking_id?: unknown } | null | undefined)?.booking_id;
  return typeof id === 'string' && /^b_[A-Za-z0-9]+$/.test(id) ? id : null;
};

/**
 * onOpen: the user tapped a notification (also the one that started the app). onReceive: one arrived while the
 * app was open. Returns the function that stops listening.
 */
export function listenForPushes({
  onOpen,
  onReceive,
}: {
  onOpen: (bookingId: string) => void;
  onReceive: (bookingId: string) => void;
}): () => void {
  if (pushSupport() !== 'ok') return () => undefined;
  try {
    const api = notifications();
    api.setNotificationHandler({
      handleNotification: async () => ({
        shouldShowBanner: true,
        shouldShowList: true,
        shouldPlaySound: false,
        shouldSetBadge: false,
      }),
    });
    const opened = api.addNotificationResponseReceivedListener((response) => {
      const id = bookingOf(response.notification.request.content.data);
      if (id) onOpen(id);
    });
    const received = api.addNotificationReceivedListener((notification) => {
      const id = bookingOf(notification.request.content.data);
      if (id) onReceive(id);
    });
    const first = api.getLastNotificationResponse();
    const id = bookingOf(first?.notification.request.content.data);
    if (id) {
      api.clearLastNotificationResponse();
      onOpen(id);
    }
    return () => {
      opened.remove();
      received.remove();
    };
  } catch (error) {
    console.info(`push: cannot listen (${error instanceof Error ? error.message : String(error)})`);
    return () => undefined;
  }
}
