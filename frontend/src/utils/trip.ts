// Reading a booked trip for display: where it is by the clock, what is still to be rated. The backend ranks,
// prices and sends the alerts; this only compares the times it sent with a time of day.
import type { BookingResponse, Journey, Leg } from '@/types';

export type Phase = 'upcoming' | 'active' | 'past';

/**
 * The phase of a ticket, by its own window (the backend's rule). The backend's `past` is always kept; its
 * `upcoming` or `active` is not, because a copy saved on the phone can be older than the trip.
 */
export function phaseOf(booking: BookingResponse, now: string): Phase {
  const at = Date.parse(now);
  if (booking.phase === 'past' || at > Date.parse(booking.ticket.valid_to)) return 'past';
  return at < Date.parse(booking.ticket.valid_from) ? 'upcoming' : 'active';
}

/** done: over; now: under way at this time; next: the coming one while waiting; later: after that. */
export type LegState = 'done' | 'now' | 'next' | 'later';

export function legStates(legs: readonly Leg[], now: string): LegState[] {
  const at = Date.parse(now);
  const states = legs.map<LegState>((leg) => {
    if (at >= Date.parse(leg.arrive)) return 'done';
    return at >= Date.parse(leg.depart) ? 'now' : 'later';
  });
  if (!states.includes('now')) {
    const coming = states.indexOf('later');
    if (coming >= 0) states[coming] = 'next';
  }
  return states;
}

export type TripStage = 'before' | 'underway' | 'finished';

export function tripStage(legs: readonly Leg[], now: string): TripStage {
  const at = Date.parse(now);
  const first = legs[0];
  const last = legs[legs.length - 1];
  if (!first || !last) return 'finished';
  if (at < Date.parse(first.depart)) return 'before';
  return at < Date.parse(last.arrive) ? 'underway' : 'finished';
}

export type BusLeg = Leg & { route_id: string; from: Leg['from'] & { stop_id: string } };

const isBusLeg = (leg: Leg): leg is BusLeg =>
  leg.mode === 'bus' && Boolean(leg.route_id) && Boolean(leg.from.stop_id);

/** The legs a crowd tap can be given for: bus legs with the route and boarding stop the feedback needs. */
export function busLegs(journey: Journey | null | undefined): BusLeg[] {
  const legs: readonly Leg[] = journey?.legs ?? [];
  return legs.filter(isBusLeg);
}

/** What this phone has sent about a booking. Crowd taps carry no identity, so only the phone knows. */
export interface FeedbackMark {
  /** leg_id -> the answer sent. */
  legs: Record<string, { crowd: 'Empty' | 'Seats' | 'Standing' | 'Packed'; could_board: boolean }>;
  stars?: number;
}

/** A finished trip with neither a rating on the server nor anything sent from this phone. */
export function needsFeedback(booking: BookingResponse, mark: FeedbackMark | undefined, now: string): boolean {
  if (booking.status !== 'confirmed' || booking.rated === true || phaseOf(booking, now) !== 'past') return false;
  return !mark || (mark.stars === undefined && Object.keys(mark.legs).length === 0);
}

/** The newest finished trip that still needs feedback (the "Rate your last ride" banner on S05). */
export function unratedTrip(
  bookings: readonly BookingResponse[],
  marks: Record<string, FeedbackMark | undefined>,
  now: string,
): BookingResponse | null {
  const waiting = bookings.filter((b) => needsFeedback(b, marks[b.booking_id], now));
  waiting.sort((a, b) => b.ticket.valid_to.localeCompare(a.ticket.valid_to));
  return waiting[0] ?? null;
}

/** Soonest first for trips still ahead, newest first for finished ones. */
export function splitTrips(
  bookings: readonly BookingResponse[],
  now: string,
): { upcoming: BookingResponse[]; past: BookingResponse[] } {
  const start = (b: BookingResponse) => b.ticket.valid_from;
  const upcoming = bookings.filter((b) => phaseOf(b, now) !== 'past');
  const past = bookings.filter((b) => phaseOf(b, now) === 'past');
  upcoming.sort((a, b) => start(a).localeCompare(start(b)));
  past.sort((a, b) => start(b).localeCompare(start(a)));
  return { upcoming, past };
}
