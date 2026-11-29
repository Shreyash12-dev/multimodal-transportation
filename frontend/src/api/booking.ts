import type { BookingRequest, BookingResponse, BookingsResponse } from '@/types';

import { apiRequest } from './client';

export const book = (body: BookingRequest) =>
  apiRequest<BookingResponse>('/v1/book', { method: 'POST', body });

export const listBookings = (when: 'upcoming' | 'past' | 'all' = 'all') =>
  apiRequest<BookingsResponse>('/v1/bookings', { query: { when } });

export const getBooking = (bookingId: string) =>
  apiRequest<BookingResponse>(`/v1/bookings/${encodeURIComponent(bookingId)}`);

/** The newest finished trip that has not been rated (the "Rate your last ride" banner). */
export function unratedTrip(bookings: BookingResponse[]): BookingResponse | null {
  const waiting = bookings.filter((b) => b.phase === 'past' && b.rated === false && b.status === 'confirmed');
  waiting.sort((a, b) => b.ticket.valid_to.localeCompare(a.ticket.valid_to));
  return waiting[0] ?? null;
}
