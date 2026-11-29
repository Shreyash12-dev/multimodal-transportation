// Bookings from the server, kept on the phone as they arrive so tickets and trips open without internet.
import { useQuery } from '@tanstack/react-query';
import { useEffect, useMemo } from 'react';

import { getBooking, listBookings } from '@/api/booking';
import { isApiError } from '@/api/errors';
import { useSession } from '@/store/session';
import { useTrips } from '@/store/trips';
import type { BookingResponse } from '@/types';

import { useOnline } from './useOnline';

/** All bookings: the server's list, or what the phone saved while there is no answer. */
export function useBookings() {
  const userId = useSession((s) => s.session?.userId);
  const tickets = useTrips((s) => s.tickets);
  const online = useOnline();
  const query = useQuery({
    queryKey: ['bookings', userId],
    queryFn: async () => {
      const response = await listBookings('all');
      useTrips.getState().saveBookings(response.bookings);
      return response.bookings;
    },
    enabled: userId !== undefined,
  });

  const bookings: BookingResponse[] = useMemo(
    () =>
      query.data
        ? query.data.map((b) => tickets[b.booking_id]?.booking ?? b)
        : Object.values(tickets).map((t) => t.booking),
    [query.data, tickets],
  );

  return {
    bookings,
    tickets,
    /** The list is the phone's copy, not the server's. */
    fromCache: !query.data,
    loading: query.isFetching && bookings.length === 0,
    fetching: query.isFetching,
    error: query.error,
    online,
    refetch: query.refetch,
  };
}

/** One booking: shown from the phone at once, refreshed from the server when it answers. */
export function useBooking(bookingId: string) {
  const saved = useTrips((s) => s.tickets[bookingId]);
  const online = useOnline();
  const query = useQuery({
    queryKey: ['booking', bookingId],
    queryFn: async () => {
      const booking = await getBooking(bookingId);
      useTrips.getState().saveBookings([booking]);
      return booking;
    },
  });

  // The server says this user has no such booking: the saved copy goes too. Any other failure keeps it.
  const gone = isApiError(query.error) && query.error.status === 404 && query.error.code === 'not_found';
  useEffect(() => {
    if (gone) useTrips.getState().removeTicket(bookingId);
  }, [gone, bookingId]);

  const booking = gone ? null : (saved?.booking ?? query.data ?? null);
  return {
    booking,
    saved: gone ? undefined : saved,
    gone,
    loading: !booking && query.isFetching,
    error: query.error,
    online,
    refetch: query.refetch,
  };
}
