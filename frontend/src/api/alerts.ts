import type { AlertsResponse } from '@/types';

import { apiRequest } from './client';

/** Unread alerts of one booking; the backend marks what it returns as read. S13 is Phase 14. */
export const getAlerts = (bookingId: string) =>
  apiRequest<AlertsResponse>('/v1/alerts', { query: { booking_id: bookingId } });
