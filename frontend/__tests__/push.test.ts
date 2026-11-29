// Push on an Android development build: the token goes to the backend; without Firebase nothing breaks.
import { Platform } from 'react-native';
import * as Notifications from 'expo-notifications';

import { setTransport } from '@/api/client';
import type { TransportRequest } from '@/api/transport';
import { useSession } from '@/store/session';
import { listenForPushes, pushSupport, registerPush, unregisterPush } from '@/utils/push';

jest.mock('expo', () => ({ ...jest.requireActual('expo'), isRunningInExpoGo: () => false }));
jest.mock('expo-notifications', () => ({
  AndroidImportance: { HIGH: 6 },
  setNotificationChannelAsync: jest.fn(async () => null),
  getPermissionsAsync: jest.fn(async () => ({ granted: true, status: 'granted' })),
  requestPermissionsAsync: jest.fn(async () => ({ granted: true, status: 'granted' })),
  getDevicePushTokenAsync: jest.fn(async () => ({ type: 'android', data: 'fcm-token-0123456789' })),
  unregisterForNotificationsAsync: jest.fn(async () => undefined),
  setNotificationHandler: jest.fn(),
  addNotificationResponseReceivedListener: jest.fn(() => ({ remove: jest.fn() })),
  addNotificationReceivedListener: jest.fn(() => ({ remove: jest.fn() })),
  getLastNotificationResponse: jest.fn(() => null),
  clearLastNotificationResponse: jest.fn(),
}));

const sent: TransportRequest[] = [];
const original = Platform.OS;
let info: jest.SpyInstance;

beforeEach(() => {
  jest.clearAllMocks();
  sent.length = 0;
  Platform.OS = 'android';
  info = jest.spyOn(console, 'info').mockImplementation(() => undefined);
  useSession.setState({ session: { accessToken: 'a', refreshToken: 'b', userId: 'u', demo: true } });
  setTransport(async (request) => {
    sent.push(request);
    return { status: 200, body: { registered: true } };
  });
});
afterEach(() => info.mockRestore());
afterAll(() => {
  Platform.OS = original;
});

describe('push registration', () => {
  it('sends the device token to POST /v1/me/device-token', async () => {
    expect(pushSupport()).toBe('ok');
    await expect(registerPush()).resolves.toBe('registered');
    expect(sent).toHaveLength(1);
    expect(sent[0]).toMatchObject({
      method: 'POST',
      path: '/v1/me/device-token',
      body: { fcm_token: 'fcm-token-0123456789', platform: 'android' },
    });
    // the channel exists before a token is asked for
    expect(Notifications.setNotificationChannelAsync).toHaveBeenCalledWith('default', expect.anything());
  });

  it('logs and carries on when Firebase is not set up', async () => {
    jest
      .mocked(Notifications.getDevicePushTokenAsync)
      .mockRejectedValueOnce(new Error('Default FirebaseApp is not initialized'));
    await expect(registerPush()).resolves.toBe('unavailable');
    expect(sent).toHaveLength(0);
    expect(info).toHaveBeenCalledWith(expect.stringContaining('Default FirebaseApp is not initialized'));
  });

  it('carries on when the server refuses the token', async () => {
    setTransport(async () => ({ status: 500, body: null }));
    await expect(registerPush()).resolves.toBe('unavailable');
  });

  it('never asks for permission by itself', async () => {
    jest
      .mocked(Notifications.getPermissionsAsync)
      .mockResolvedValueOnce({ granted: false, status: 'undetermined' } as never);
    await expect(registerPush()).resolves.toBe('denied');
    expect(Notifications.requestPermissionsAsync).not.toHaveBeenCalled();
    expect(Notifications.getDevicePushTokenAsync).not.toHaveBeenCalled();
  });

  it('opens the trip a tapped notification is about, and ignores other data', () => {
    const onOpen = jest.fn();
    const response = (data: unknown) => ({ notification: { request: { content: { data } } } }) as never;
    jest.mocked(Notifications.getLastNotificationResponse).mockReturnValueOnce(response({ booking_id: 'b_5531' }));
    const stop = listenForPushes({ onOpen, onReceive: jest.fn() });
    expect(onOpen).toHaveBeenCalledWith('b_5531');
    const tapped = jest.mocked(Notifications.addNotificationResponseReceivedListener).mock.calls[0]![0];
    tapped(response({ booking_id: '../profile' }));
    tapped(response({}));
    expect(onOpen).toHaveBeenCalledTimes(1);
    stop();
  });

  it('unregisters on log out', async () => {
    await unregisterPush();
    expect(Notifications.unregisterForNotificationsAsync).toHaveBeenCalled();
  });
});
