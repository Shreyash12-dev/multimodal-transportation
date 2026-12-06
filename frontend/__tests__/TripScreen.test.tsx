// S13: the leg under way, the alerts polled every 30 s, and "Find another route".
import { onlineManager } from '@tanstack/react-query';
import { act, fireEvent, screen, within } from '@testing-library/react-native';
import { router, useIsFocused, useLocalSearchParams } from 'expo-router';
import * as Location from 'expo-location';

import Trip from '@/app/(tabs)/(trips)/trip/[bookingId]';
import { usePlan } from '@/store/plan';
import { usePrefs } from '@/store/prefs';
import { useTrips } from '@/store/trips';
import type { Alert, OrchestratorInput } from '@/types';
import { registerPush } from '@/utils/push';

import { callsTo, clearClients, demoBooking, mockBackend, renderScreen, seedTickets, sent, signIn, unnamedControls } from './helpers/app';

jest.mock('expo-router', () => ({
  router: { push: jest.fn(), replace: jest.fn(), back: jest.fn(), dismissTo: jest.fn(), canGoBack: () => true },
  useLocalSearchParams: jest.fn(),
  useIsFocused: jest.fn(() => true),
}));

const delay: Alert = {
  id: 'a_1',
  booking_id: 'b_test0001',
  type: 'delay',
  message: 'Bus 125 is running about 15 min late.',
  suggested_action: 'rebook',
  created_at: '2026-11-12T07:55:00+05:30',
};

/** The backend returns an alert until the app acknowledges it (Known issue 72). */
let waiting: Alert[] = [];
const serve = () =>
  mockBackend({
    handle: (r) => {
      if (r.path === '/v1/bookings/b_test0001') return { status: 200, body: demoBooking({ phase: 'active' }) };
      if (r.path === '/v1/alerts') return { status: 200, body: { alerts: waiting } };
      const read = /^\/v1\/alerts\/(.+)\/read$/.exec(r.path);
      if (read && r.method === 'POST') {
        waiting = waiting.filter((a) => a.id !== read[1]);
        return { status: 200, body: { id: read[1], read: true } };
      }
      return undefined;
    },
  });
const open = async () => {
  jest.mocked(useLocalSearchParams).mockReturnValue({ bookingId: 'b_test0001' });
  await renderScreen(<Trip />, () => jest.advanceTimersByTimeAsync(10));
  await tick(10);
};
const tick = (ms: number) => act(async () => jest.advanceTimersByTimeAsync(ms));
const polls = () => callsTo('GET /v1/alerts').length;

beforeEach(() => {
  // the middle of the bus ride
  jest.useFakeTimers({ now: new Date('2026-11-12T08:00:00+05:30') });
  jest.clearAllMocks();
  jest.mocked(useIsFocused).mockReturnValue(true);
  signIn();
  usePrefs.setState({ language: 'en', maxWalkM: 800 });
  usePlan.getState().reset();
  usePlan.setState({ demoTime: false });
  seedTickets(demoBooking({ phase: 'active' }));
  waiting = [];
  serve();
});
afterEach(async () => {
  await act(async () => onlineManager.setOnline(true));
  clearClients();
  jest.useRealTimers();
});

describe('S13 Active trip', () => {
  it('highlights the leg under way by the clock, in words', async () => {
    await open();
    expect(within(screen.getByTestId('leg-l1')).getByText('Done')).toBeTruthy();
    expect(within(screen.getByTestId('leg-l2')).getByText('Now')).toBeTruthy();
    expect(screen.getByTestId('leg-l2').props.accessibilityState).toEqual({ selected: true });
    expect(screen.getByTestId('leg-l3').props.accessibilityState).toEqual({ selected: false });
    expect(screen.getByText('On the way')).toBeTruthy();
    expect(unnamedControls()).toEqual([]);
  });

  it('moves on with the clock', async () => {
    await open();
    await tick(37 * 60_000); // 08:37, walking to the college
    expect(within(screen.getByTestId('leg-l2')).getByText('Done')).toBeTruthy();
    expect(within(screen.getByTestId('leg-l3')).getByText('Now')).toBeTruthy();
    await tick(5 * 60_000);
    expect(screen.getByText('Trip finished')).toBeTruthy();
    expect(screen.queryByTestId('leg-state-now')).toBeNull();
  });

  it('asks for alerts every 30 seconds while open and keeps what it got', async () => {
    waiting = [delay];
    await open();
    expect(polls()).toBe(1);
    expect(callsTo('GET /v1/alerts')[0]!.query).toEqual({ booking_id: 'b_test0001' });
    const card = within(screen.getByTestId('alert-card'));
    expect(card.getByText('Delay')).toBeTruthy();
    expect(card.getByText('Bus 125 is running about 15 min late.')).toBeTruthy();
    expect(card.getByText('Find another route')).toBeTruthy();

    await tick(29_000);
    expect(polls()).toBe(1);
    await tick(1_500);
    expect(polls()).toBe(2);
    await tick(30_000);
    expect(polls()).toBe(3);
    // kept, then acknowledged once: the backend stops returning it, the phone still shows it
    expect(callsTo(`POST /v1/alerts/${delay.id}/read`)).toHaveLength(1);
    expect(screen.getAllByTestId('alert-card')).toHaveLength(1);
    expect(useTrips.getState().alerts['b_test0001']).toHaveLength(1);
  });

  it('shows a later alert on top, with one button for the newest rebook suggestion', async () => {
    waiting = [delay];
    await open();
    waiting = [{ ...delay, id: 'a_2', message: 'Bus 125 is running about 25 min late.' }];
    await tick(30_500);
    const cards = screen.getAllByTestId('alert-card');
    expect(within(cards[0]!).getByText('Bus 125 is running about 25 min late.')).toBeTruthy();
    expect(screen.getAllByTestId('alert-rebook')).toHaveLength(1);
  });

  it('offers nothing for an alert without a suggestion, and names unknown types "Alert"', async () => {
    waiting = [{ ...delay, type: 'diversion', suggested_action: null }];
    await open();
    expect(screen.getByText('Alert')).toBeTruthy();
    expect(screen.queryByTestId('alert-rebook')).toBeNull();
  });

  it('does not poll when the screen is not open', async () => {
    jest.mocked(useIsFocused).mockReturnValue(false);
    await open();
    await tick(90_000);
    expect(polls()).toBe(0);
  });

  it('re-plans from the current location to the trip\'s end', async () => {
    jest.mocked(Location.getForegroundPermissionsAsync).mockResolvedValue({ granted: true, status: 'granted' } as never);
    jest.mocked(Location.getCurrentPositionAsync).mockResolvedValue({
      coords: { latitude: 18.56, longitude: 73.8 },
    } as never);
    waiting = [delay];
    await open();
    await fireEvent.press(screen.getByTestId('alert-rebook'));
    await tick(100);

    const request = sent[0] as OrchestratorInput;
    // planned from the app's clock, not from the booked time
    expect(request.now.slice(0, 16)).toBe('2026-11-12T08:00');
    expect(request).toMatchObject({
      input_type: 'form',
      user_location: { lat: 18.56, lon: 73.8 },
      form: {
        origin: { name: 'My location', lat: 18.56, lon: 73.8 },
        destination: { name: 'COEP', lat: 18.5293, lon: 73.8568 },
        depart_after: request.now,
        constraints: { max_cost_inr: 100, arrive_by: '2026-11-12T09:00:00+05:30', max_walk_m: 800 },
      },
    });
    expect(request.request_id).not.toBe('r_8f21');
    expect(usePlan.getState().lastResults?.request_id).toBeDefined();
    expect(router.push).toHaveBeenCalledWith('/results', { withAnchor: true });
  });

  it('starts from the leg under way when the location is unavailable', async () => {
    jest.mocked(Location.getForegroundPermissionsAsync).mockResolvedValue({ granted: false, status: 'denied' } as never);
    waiting = [delay];
    await open();
    await fireEvent.press(screen.getByTestId('alert-rebook'));
    await tick(100);
    expect(sent[0]!.form!.origin).toEqual({
      name: 'Hinjewadi Phase 1 (Shivaji Chowk)',
      lat: 18.5899,
      lon: 73.7405,
    });
  });

  it('waits for the network and says so', async () => {
    seedTickets(demoBooking({ phase: 'active' }));
    await act(async () => onlineManager.setOnline(false));
    await open();
    await tick(60_000);
    expect(polls()).toBe(0);
    expect(screen.getByTestId('alert-note')).toHaveTextContent(/No internet/);
    expect(screen.getByTestId('leg-timeline')).toBeTruthy();
    // back online: polling starts again by itself
    await act(async () => onlineManager.setOnline(true));
    await tick(100);
    expect(polls()).toBe(1);
  });

  it('says push is not available here instead of failing', async () => {
    await open();
    // Jest runs like Expo Go, where no push can arrive.
    expect(screen.getByTestId('push-message')).toHaveTextContent(/Expo Go/);
    const info = jest.spyOn(console, 'info').mockImplementation(() => undefined);
    await expect(registerPush()).resolves.toBe('unsupported');
    expect(info).toHaveBeenCalledWith(expect.stringContaining('alerts are checked'));
    info.mockRestore();
  });
});
