// What the phone keeps about booked trips: the tickets (so they open offline), the alerts already received
// (the backend returns each one once) and the feedback sent (crowd taps carry no identity, so only the phone
// knows about them). Saved in MMKV, or AsyncStorage in Expo Go and on web.
import { create } from 'zustand';
import { createJSONStorage, persist } from 'zustand/middleware';

import type { Alert, BookingResponse, OrchestratorInput } from '@/types';
import { storage } from '@/utils/storage';
import type { FeedbackMark } from '@/utils/trip';

/** Enough for a long history; the oldest tickets are dropped first. */
const MAX_TICKETS = 50;

export interface SavedTicket {
  booking: BookingResponse;
  /** The plan request that was booked (this phone's bookings only): rebooking repeats its limits. */
  request: OrchestratorInput | null;
  startName: string | null;
  destinationName: string | null;
}

export type TripExtra = Partial<Omit<SavedTicket, 'booking'>>;

interface TripsState {
  hydrated: boolean;
  tickets: Record<string, SavedTicket>;
  /** booking_id -> alerts, newest first. */
  alerts: Record<string, Alert[]>;
  feedback: Record<string, FeedbackMark>;
  saveBookings: (bookings: readonly BookingResponse[], extra?: TripExtra) => void;
  removeTicket: (bookingId: string) => void;
  addAlerts: (bookingId: string, alerts: readonly Alert[]) => void;
  markLeg: (bookingId: string, legId: string, answer: FeedbackMark['legs'][string]) => void;
  markStars: (bookingId: string, stars: number) => void;
  reset: () => void;
}

const EMPTY = { tickets: {}, alerts: {}, feedback: {} };

/** A newer copy of a booking keeps what it does not carry (the booking answer has no phase, for example). */
function merged(saved: SavedTicket | undefined, booking: BookingResponse, extra: TripExtra): SavedTicket {
  const old = saved?.booking;
  return {
    request: extra.request ?? saved?.request ?? null,
    startName: extra.startName ?? saved?.startName ?? null,
    destinationName: extra.destinationName ?? saved?.destinationName ?? null,
    booking: {
      ...booking,
      journey: booking.journey ?? old?.journey ?? null,
      passengers: booking.passengers ?? old?.passengers ?? null,
      rated: booking.rated ?? old?.rated ?? null,
    },
  };
}

function newest(tickets: Record<string, SavedTicket>): Record<string, SavedTicket> {
  const entries = Object.entries(tickets);
  if (entries.length <= MAX_TICKETS) return tickets;
  entries.sort((a, b) => b[1].booking.ticket.valid_from.localeCompare(a[1].booking.ticket.valid_from));
  return Object.fromEntries(entries.slice(0, MAX_TICKETS));
}

const alertKey = (a: Alert) => a.id ?? `${a.type}|${a.message}`;

export const useTrips = create<TripsState>()(
  persist(
    (set) => ({
      hydrated: false,
      ...EMPTY,
      saveBookings: (bookings, extra = {}) =>
        set((s) => {
          const tickets = { ...s.tickets };
          for (const booking of bookings) {
            tickets[booking.booking_id] = merged(tickets[booking.booking_id], booking, extra);
          }
          return { tickets: newest(tickets) };
        }),
      removeTicket: (bookingId) =>
        set((s) => {
          const tickets = { ...s.tickets };
          const alerts = { ...s.alerts };
          delete tickets[bookingId];
          delete alerts[bookingId];
          return { tickets, alerts };
        }),
      addAlerts: (bookingId, incoming) =>
        set((s) => {
          const known = s.alerts[bookingId] ?? [];
          const seen = new Set(known.map(alertKey));
          const fresh = incoming.filter((a) => !seen.has(alertKey(a)));
          if (fresh.length === 0) return {};
          // The backend sends oldest first; the screen shows newest first.
          return { alerts: { ...s.alerts, [bookingId]: [...[...fresh].reverse(), ...known] } };
        }),
      markLeg: (bookingId, legId, answer) =>
        set((s) => {
          const mark = s.feedback[bookingId] ?? { legs: {} };
          return {
            feedback: { ...s.feedback, [bookingId]: { ...mark, legs: { ...mark.legs, [legId]: answer } } },
          };
        }),
      markStars: (bookingId, stars) =>
        set((s) => ({
          feedback: { ...s.feedback, [bookingId]: { ...(s.feedback[bookingId] ?? { legs: {} }), stars } },
        })),
      reset: () => set(EMPTY),
    }),
    {
      name: 'travel.trips',
      version: 1,
      storage: createJSONStorage(() => storage),
      partialize: (s) => ({ tickets: s.tickets, alerts: s.alerts, feedback: s.feedback }),
      onRehydrateStorage: () => () => useTrips.setState({ hydrated: true }),
    },
  ),
);
