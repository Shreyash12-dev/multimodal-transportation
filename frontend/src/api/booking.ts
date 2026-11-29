import type { BookingRequest, BookingResponse, BookingsResponse } from '@/types';

import { apiRequest } from './client';

export const book = (body: BookingRequest) =>
  apiRequest<BookingResponse>('/v1/book', { method: 'POST', body });

export const listBookings = (when: 'upcoming' | 'past' | 'all' = 'all') =>
  apiRequest<BookingsResponse>('/v1/bookings', { query: { when } });

export const getBooking = (bookingId: string) =>
  apiRequest<BookingResponse>(`/v1/bookings/${encodeURIComponent(bookingId)}`);
