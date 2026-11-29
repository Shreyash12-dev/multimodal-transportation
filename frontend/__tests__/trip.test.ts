// The trip helpers: phases, leg states, what still needs feedback, rebooking and night mode.
import { useTrips } from '@/store/trips';
import { effectiveWeights, nightActive } from '@/utils/night';
import { buildRebook, tripDestination, tripPosition } from '@/utils/rebook';
import { busLegs, legStates, needsFeedback, phaseOf, splitTrips, tripStage } from '@/utils/trip';
import { DEFAULT_WEIGHTS } from '@/utils/weights';

import { CONFIG, demoBooking, formRequest } from './helpers/app';

const at = (clock: string) => `2026-11-10T${clock}:00+05:30`;
const journey = demoBooking().journey!;

describe('ticket phase', () => {
  const ticket = demoBooking({ phase: null });
  it('follows the ticket window when the backend sent no phase', () => {
    expect([at('07:00'), at('08:00'), at('09:36')].map((now) => phaseOf(ticket, now))).toEqual([
      'upcoming',
      'active',
      'past',
    ]);
  });
  it('moves an old saved copy on with the clock, and keeps a "past" from the backend', () => {
    const saved = { ...ticket, phase: 'upcoming' as const };
    expect([phaseOf(saved, at('08:00')), phaseOf(saved, at('10:00'))]).toEqual(['active', 'past']);
    expect(phaseOf({ ...ticket, phase: 'past' }, at('07:00'))).toBe('past');
  });
  it('splits trips: soonest upcoming first, newest past first', () => {
    const on = (id: string, day: string) =>
      demoBooking({
        booking_id: id,
        phase: null,
        ticket: { qr_payload: id, valid_from: `${day}T07:00:00+05:30`, valid_to: `${day}T09:00:00+05:30` },
      });
    const { upcoming, past } = splitTrips(
      [on('b_c', '2026-11-12'), on('b_a', '2026-11-08'), on('b_d', '2026-11-11'), on('b_b', '2026-11-09')],
      at('12:00'),
    );
    expect(upcoming.map((b) => b.booking_id)).toEqual(['b_d', 'b_c']);
    expect(past.map((b) => b.booking_id)).toEqual(['b_b', 'b_a']);
  });
});

describe('leg states', () => {
  const states = (clock: string) => legStates(journey.legs, at(clock));
  it('marks the leg under way, the next one while waiting, and the done ones', () => {
    expect(states('07:30')).toEqual(['next', 'later', 'later']);
    expect(states('07:42')).toEqual(['now', 'later', 'later']);
    expect(states('07:47')).toEqual(['done', 'next', 'later']);
    expect(states('07:50')).toEqual(['done', 'now', 'later']);
    expect(states('08:37')).toEqual(['done', 'done', 'now']);
    expect(states('08:38')).toEqual(['done', 'done', 'done']);
  });
  it('knows the stage of the trip', () => {
    expect(['07:00', '08:00', '09:00'].map((c) => tripStage(journey.legs, at(c)))).toEqual([
      'before',
      'underway',
      'finished',
    ]);
  });
});

describe('feedback', () => {
  it('asks only about bus legs with a route and a boarding stop', () => {
    expect(busLegs(journey).map((l) => [l.leg_id, l.route_id, l.from.stop_id])).toEqual([
      ['l2', 'PUN:125', 'PUN:S_2231'],
    ]);
    expect(busLegs(null)).toEqual([]);
  });
  it('is missing for a finished, confirmed, unrated trip with nothing sent', () => {
    const past = demoBooking();
    expect(needsFeedback(past, undefined, at('12:00'))).toBe(true);
    expect(needsFeedback(past, { legs: {} }, at('12:00'))).toBe(true);
    expect(needsFeedback(past, { legs: { l2: { crowd: 'Empty', could_board: true } } }, at('12:00'))).toBe(false);
    expect(needsFeedback({ ...past, rated: true }, undefined, at('12:00'))).toBe(false);
    expect(needsFeedback({ ...past, status: 'cancelled' }, undefined, at('12:00'))).toBe(false);
    expect(needsFeedback({ ...past, phase: 'upcoming' }, undefined, at('07:00'))).toBe(false);
  });
});

describe('Find another route', () => {
  it('goes from here to the end of the trip, keeping the booked limits', () => {
    const request = buildRebook({
      from: { name: 'My location', lat: 18.56, lon: 73.8 },
      to: tripDestination(journey, 'Destination')!,
      now: at('08:00'),
      language: 'mr',
      booked: { ...formRequest(), ui_overrides: { night_mode: true } },
      maxWalkM: 500,
      requestId: 'r_new00001',
    });
    expect(request).toEqual({
      request_id: 'r_new00001',
      input_type: 'form',
      language_hint: 'mr',
      user_location: { lat: 18.56, lon: 73.8 },
      now: at('08:00'),
      ui_overrides: { night_mode: true },
      form: {
        origin: { name: 'My location', lat: 18.56, lon: 73.8 },
        destination: { name: 'COEP', lat: 18.5293, lon: 73.8568 },
        depart_after: at('08:00'),
        constraints: { max_cost_inr: 100, arrive_by: at('09:00'), max_walk_m: 800 },
      },
    });
  });
  it('drops a deadline that has passed, and uses the saved walk limit when the request is unknown', () => {
    const base = {
      from: { name: 'A', lat: 18.5, lon: 73.8 },
      to: { name: 'B', lat: 18.52, lon: 73.85 },
      language: 'en' as const,
      maxWalkM: 500,
    };
    expect(buildRebook({ ...base, now: at('09:30'), booked: formRequest() }).form!.constraints).toEqual({
      max_cost_inr: 100,
      max_walk_m: 800,
    });
    expect(buildRebook({ ...base, now: at('08:00'), booked: null }).form!.constraints).toEqual({ max_walk_m: 500 });
  });
  it('needs coordinates', () => {
    const blank = { ...journey, legs: [{ ...journey.legs[0], from: {}, to: {} }] as typeof journey.legs };
    expect(tripDestination(blank, 'x')).toBeNull();
    expect(tripPosition(blank, at('07:00'), 'x')).toBeNull();
    expect(tripPosition(journey, at('08:00'), 'x')?.name).toBe('Hinjewadi Phase 1 (Shivaji Chowk)');
  });
});

describe('night profile', () => {
  const pune = { lat: 18.52, lon: 73.85 };
  it('follows the toggle, then the saved setting, then sunset', () => {
    expect(nightActive(null, 'auto', at('12:00'), pune)).toBe(false);
    expect(nightActive(null, 'auto', at('19:00'), pune)).toBe(true);
    expect(nightActive(null, 'on', at('12:00'), pune)).toBe(true);
    expect(nightActive(null, 'off', at('23:00'), pune)).toBe(false);
    expect(nightActive(false, 'on', at('23:00'), pune)).toBe(false);
    expect(nightActive(true, 'off', at('12:00'), pune)).toBe(true);
  });
  it('puts sliders over the night profile over saved priorities', () => {
    const night = CONFIG.night_weights!;
    const saved = DEFAULT_WEIGHTS;
    const sliders = { ...saved, cost: 0.4 };
    expect(effectiveWeights({ sliders, night: true, nightWeights: night, saved }).source).toBe('sliders');
    expect(effectiveWeights({ sliders: null, night: true, nightWeights: night, saved }).weights).toBe(night);
    expect(effectiveWeights({ sliders: null, night: false, nightWeights: night, saved }).weights).toBe(saved);
    expect(effectiveWeights({ sliders: null, night: true, nightWeights: null, saved }).source).toBe('saved');
  });
});

describe('the trip store', () => {
  beforeEach(() => useTrips.getState().reset());
  it('keeps what a newer copy of a booking does not carry', () => {
    const trips = useTrips.getState();
    trips.saveBookings([demoBooking()], { destinationName: 'COEP' });
    trips.saveBookings([demoBooking({ journey: null, passengers: null, rated: null, phase: 'past' })]);
    const kept = useTrips.getState().tickets['b_test0001']!;
    expect(kept.destinationName).toBe('COEP');
    expect(kept.booking.journey?.journey_id).toBe('j_001');
    expect(kept.booking.passengers).toBe(1);
  });
  it('keeps each alert once, newest first', () => {
    const alert = (id: string) => ({ id, type: 'delay', message: id });
    useTrips.getState().addAlerts('b_1', [alert('a_1'), alert('a_2')]);
    useTrips.getState().addAlerts('b_1', [alert('a_2'), alert('a_3')]);
    expect(useTrips.getState().alerts['b_1']!.map((a) => a.id)).toEqual(['a_3', 'a_2', 'a_1']);
  });
  it('keeps at most 50 tickets, dropping the oldest', () => {
    const many = Array.from({ length: 55 }, (_, i) =>
      demoBooking({
        booking_id: `b_${i}`,
        ticket: {
          qr_payload: `${i}`,
          valid_from: `2026-01-01T00:${String(i).padStart(2, '0')}:00+05:30`,
          valid_to: '2026-01-01T09:00:00+05:30',
        },
      }),
    );
    useTrips.getState().saveBookings(many);
    const ids = Object.keys(useTrips.getState().tickets);
    expect(ids).toHaveLength(50);
    expect(ids).not.toContain('b_0');
    expect(ids).toContain('b_54');
  });
});
