// S15: upcoming and past bookings, "Rate this ride" where feedback is missing, and the offline copy.
import { onlineManager } from '@tanstack/react-query';
import { act, fireEvent, screen, within } from '@testing-library/react-native';
import { router } from 'expo-router';

import Trips from '@/app/(tabs)/(trips)/trips';
import { usePrefs } from '@/store/prefs';
import { useTrips } from '@/store/trips';
import type { BookingResponse } from '@/types';

import { callsTo, clearClients, demoBooking, mockBackend, renderScreen, seedTickets, signIn, unnamedControls } from './helpers/app';

jest.mock('expo-router', () => ({
  router: { push: jest.fn(), replace: jest.fn(), back: jest.fn(), dismissTo: jest.fn(), canGoBack: () => true },
}));

const booking = (id: string, change: Partial<BookingResponse>) =>
  demoBooking({
    booking_id: id,
    ticket: {
      qr_payload: `TKT|${id}|j_001`,
      valid_from: '2026-11-10T07:30:00+05:30',
      valid_to: '2026-11-10T09:35:00+05:30',
    },
    ...change,
  });
const later = {
  qr_payload: 'TKT|b_next|j_001',
  valid_from: '2099-11-10T07:30:00+05:30',
  valid_to: '2099-11-10T09:35:00+05:30',
};
const LIST = [
  booking('b_next', { phase: 'upcoming', ticket: later }),
  booking('b_ride', { phase: 'past', rated: false }),
  booking('b_rated', { phase: 'past', rated: true }),
  booking('b_off', { phase: 'past', status: 'cancelled' }),
];
const serve = (bookings: BookingResponse[] = LIST) =>
  mockBackend({
    handle: (r) => (r.path === '/v1/bookings' ? { status: 200, body: { bookings } } : undefined),
  });

beforeEach(() => {
  jest.clearAllMocks();
  signIn();
  usePrefs.setState({ language: 'en' });
  useTrips.getState().reset();
});
afterEach(async () => {
  await act(async () => onlineManager.setOnline(true));
  clearClients();
});

describe('S15 Trip history', () => {
  it('lists upcoming and past bookings with status and route', async () => {
    serve();
    await renderScreen(<Trips />);
    await screen.findByTestId('trip-card-b_next');
    expect(callsTo('GET /v1/bookings')[0]!.query).toEqual({ when: 'all' });
    const upcoming = within(screen.getByTestId('trip-card-b_next'));
    expect(upcoming.getByText('Upcoming')).toBeTruthy();
    expect(upcoming.getByText('Confirmed')).toBeTruthy();
    expect(upcoming.getByText('Hinjewadi Phase 1 to COEP')).toBeTruthy();
    expect(upcoming.getByText(/₹35 · Demo ticket/)).toBeTruthy();
    expect(within(screen.getByTestId('trip-card-b_off')).getByText('Cancelled')).toBeTruthy();
    expect(unnamedControls()).toEqual([]);
  });

  it('offers "Rate this ride" only where feedback is missing', async () => {
    serve();
    await renderScreen(<Trips />);
    await screen.findByTestId('rate-b_ride');
    for (const id of ['b_next', 'b_rated', 'b_off']) expect(screen.queryByTestId(`rate-${id}`)).toBeNull();
    // a crowd tap from this phone counts as feedback
    await act(async () => useTrips.getState().markLeg('b_ride', 'l2', { crowd: 'Empty', could_board: true }));
    expect(screen.queryByTestId('rate-b_ride')).toBeNull();
  });

  it('opens the ticket, the trip or the feedback', async () => {
    serve();
    await renderScreen(<Trips />);
    await screen.findByTestId('trip-card-b_ride');
    await fireEvent.press(screen.getByTestId('trip-b_ride'));
    await fireEvent.press(screen.getByTestId('rate-b_ride'));
    await fireEvent.press(screen.getByTestId('open-trip-b_next'));
    expect(jest.mocked(router.push).mock.calls.map((c) => c[0])).toEqual([
      '/ticket/b_ride',
      '/feedback/b_ride',
      '/trip/b_next',
    ]);
  });

  it('shows the tickets saved on the phone without internet, and refreshes when back', async () => {
    seedTickets(booking('b_kept', { phase: 'past' }));
    serve();
    await act(async () => onlineManager.setOnline(false));
    await renderScreen(<Trips />);
    expect(screen.getByTestId('trip-card-b_kept')).toBeTruthy();
    expect(screen.getByText(/Showing trips saved on this phone/)).toBeTruthy();
    expect(callsTo('GET /v1/bookings')).toHaveLength(0);
    await act(async () => onlineManager.setOnline(true));
    await screen.findByTestId('trip-card-b_next');
    expect(screen.queryByTestId('offline')).toBeNull();
  });

  it('keeps every fetched booking on the phone', async () => {
    serve();
    await renderScreen(<Trips />);
    await screen.findByTestId('trip-card-b_next');
    expect(Object.keys(useTrips.getState().tickets).sort()).toEqual(['b_next', 'b_off', 'b_rated', 'b_ride']);
  });

  it('says there are no trips yet', async () => {
    serve([]);
    await renderScreen(<Trips />);
    await screen.findByTestId('trips-empty');
    expect(screen.getByText('No trips yet')).toBeTruthy();
  });
});
