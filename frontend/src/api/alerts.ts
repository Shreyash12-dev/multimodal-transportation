import type { AlertsResponse } from '@/types';

import { apiRequest } from './client';

/** Unread alerts of one booking. Reading changes nothing on the backend (Known issue 72). */
export const getAlerts = (bookingId: string) =>
  apiRequest<AlertsResponse>('/v1/alerts', { query: { booking_id: bookingId } });

/** Acknowledge an alert the phone has kept: the next poll no longer returns it. */
export const markAlertRead = (alertId: string) =>
  apiRequest<{ id: string; read: boolean }>(`/v1/alerts/${encodeURIComponent(alertId)}/read`, { method: 'POST' });
