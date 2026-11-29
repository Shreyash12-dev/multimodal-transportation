import type { ConfigResponse, Preferences } from '@/types';

import { apiRequest } from './client';

export const getConfig = () => apiRequest<ConfigResponse>('/v1/config', { auth: false });

export const getPreferences = () => apiRequest<Preferences>('/v1/me/preferences');

/** saved_places left out = the backend keeps the saved home / college / work. */
export const putPreferences = (body: Preferences) =>
  apiRequest<Preferences>('/v1/me/preferences', { method: 'PUT', body });

export const deleteMyData = () => apiRequest<{ deleted: boolean }>('/v1/me', { method: 'DELETE' });

export const registerDeviceToken = (fcmToken: string, platform: 'android' | 'ios' | 'web') =>
  apiRequest<{ registered: boolean }>('/v1/me/device-token', {
    method: 'POST',
    body: { fcm_token: fcmToken, platform },
  });
