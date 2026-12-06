// S11: the review, the demo label, and exactly what POST /v1/book is sent.
import { onlineManager } from '@tanstack/react-query';
import { act, fireEvent, screen, waitFor, within } from '@testing-library/react-native';
import { router, useLocalSearchParams } from 'expo-router';

import Booking from '@/app/(tabs)/(plan)/booking/[journeyId]';
import { usePrefs } from '@/store/prefs';
import { useTrips } from '@/store/trips';
import { bookingFare, bookingTotal } from '@/utils/booking';

import { callsTo, clearClients, demoResponse, mockBackend, renderScreen, seedResults, unnamedControls } from './helpers/app';

jest.mock('expo-router', () => ({
  router: { push: jest.fn(), replace: jest.fn(), back: jest.fn(), dismissTo: jest.fn(), canGoBack: () => true },
  useLocalSearchParams: jest.fn(),
}));

const open = async (journeyId = 'j_001') => {
  jest.mocked(useLocalSearchParams).mockReturnValue({ journeyId });
  await renderScreen(<Booking />);
};
const total = () => within(screen.getByTestId('booking-total'));

beforeEach(() => {
  jest.clearAllMocks();
  mockBackend();
  seedResults();
  useTrips.getState().reset();
});
afterEach(async () => {
  await act(async () => onlineManager.setOnline(true));
  clearClients();
});

describe('S11 Booking review', () => {
  it('shows the trip, the cost and the permanent demo label', async () => {
    await open();
    expect(screen.getByTestId('demo-pay-label')).toBeTruthy();
    expect(screen.getByText('Demo only: no real payment')).toBeTruthy();
    expect(screen.getByText('Hinjewadi Phase 1 to COEP')).toBeTruthy();
    expect(total().getByText('₹35')).toBeTruthy();
    expect(screen.getByText('Demo (no money is taken)')).toBeTruthy();
    expect(unnamedControls()).toEqual([]);
  });

  it('takes one to four passengers', async () => {
    await open();
    await fireEvent.press(screen.getByTestId('stepper-minus'));
    expect(total().getByText('₹35')).toBeTruthy();
    for (let i = 0; i < 6; i += 1) await fireEvent.press(screen.getByTestId('stepper-plus'));
    expect(screen.getByLabelText('Passengers: 4')).toBeTruthy();
    expect(total().getByText('₹140')).toBeTruthy();
    expect([bookingTotal(35, 2), bookingTotal(33.35, 3)]).toEqual([70, 100.05]);
  });

  it('multiplies per-person fares only; an auto is shared (three to an auto)', async () => {
    const response = demoResponse();
    const rec = response.recommendations![0]!;
    const journey = {
      ...rec.journey,
      last_mile: { mode: 'auto' as const, distance_m: 2500, duration_min: 9, cost_inr: 90, is_estimate: true },
    };
    const metrics = { ...rec.metrics, total_cost_inr: 120, fare_per_person_inr: 30, fare_per_vehicle_inr: 90 };
    expect(bookingFare(metrics, journey, 1).total).toBe(120);
    expect(bookingFare(metrics, journey, 3).total).toBe(30 * 3 + 90);
    expect(bookingFare(metrics, journey, 4)).toMatchObject({ vehicles: 2, total: 30 * 4 + 90 * 2 });
    const cab = { ...journey, last_mile: { ...journey.last_mile, mode: 'cab' as const } };
    expect(bookingFare(metrics, cab, 4)).toMatchObject({ vehicles: 1, total: 210 });
    expect(bookingFare({ ...metrics, fare_per_person_inr: null }, journey, 2).total).toBe(240); // older plan

    seedResults({ ...response, recommendations: [{ ...rec, journey, metrics }, ...response.recommendations!.slice(1)] });
    await open(rec.journey.journey_id);
    for (let i = 0; i < 2; i += 1) await fireEvent.press(screen.getByTestId('stepper-plus'));
    expect(within(screen.getByTestId('booking-per-vehicle')).getByText('Auto / cab, shared (per vehicle, 1 needed)')).toBeTruthy();
    expect(total().getByText('₹180')).toBeTruthy(); // 3 x ₹30 + one auto ₹90
  });

  it('marks an estimated cost as one', async () => {
    await open('j_002');
    expect(total().getByText('~₹66')).toBeTruthy();
    expect(total().getByLabelText('Estimate')).toBeTruthy();
  });

  it('sends the journey, the plan, the passengers and demo payment, then opens the ticket', async () => {
    await open();
    await fireEvent.press(screen.getByTestId('stepper-plus'));
    await fireEvent.press(screen.getByTestId('booking-confirm'));
    await waitFor(() => expect(router.push).toHaveBeenCalled());

    const [request] = callsTo('POST /v1/book');
    expect(callsTo('POST /v1/book')).toHaveLength(1);
    expect(request!.body).toEqual({
      journey_id: 'j_001',
      request_id: 'r_8f21',
      passengers: 2,
      payment_mode: 'demo',
    });
    const [id] = Object.keys(useTrips.getState().tickets);
    expect(router.dismissTo).toHaveBeenCalledWith('/results');
    expect(router.push).toHaveBeenCalledWith(`/ticket/${id}`, { withAnchor: true });
    // Saved at once, so the ticket opens without internet.
    expect(useTrips.getState().tickets[id!]).toMatchObject({
      destinationName: 'COEP',
      request: { request_id: 'r_8f21' },
      booking: { total_cost_inr: 70, passengers: 2, journey: { journey_id: 'j_001' } },
    });
  });

  it('offers "Plan again" when the plan has expired (404)', async () => {
    mockBackend({
      handle: (r) =>
        r.path === '/v1/book'
          ? { status: 404, body: { error: { code: 'not_found', message: 'This plan has expired.' } } }
          : undefined,
    });
    await open();
    await fireEvent.press(screen.getByTestId('booking-confirm'));
    await screen.findByTestId('booking-expired');
    expect(screen.getByText('This plan has expired')).toBeTruthy();
    expect(screen.queryByTestId('booking-confirm')).toBeNull();
    expect(screen.getByTestId('demo-pay-label')).toBeTruthy();
    await fireEvent.press(screen.getByTestId('booking-plan-again'));
    expect(router.dismissTo).toHaveBeenCalledWith('/plan');
    expect(useTrips.getState().tickets).toEqual({});
  });

  it('says what went wrong for another failure and lets the user try again', async () => {
    mockBackend({ handle: (r) => (r.path === '/v1/book' ? { status: 500, body: null } : undefined) });
    await open();
    await fireEvent.press(screen.getByTestId('booking-confirm'));
    await screen.findByTestId('booking-error');
    expect(screen.getByText('The server had a problem. Please try again.')).toBeTruthy();
    expect(screen.getByTestId('booking-confirm').props.accessibilityState.disabled).toBe(false);
  });

  it('cannot confirm without internet', async () => {
    await open();
    await act(async () => onlineManager.setOnline(false));
    expect(screen.getByTestId('booking-offline')).toBeTruthy();
    expect(screen.getByTestId('booking-confirm').props.accessibilityState.disabled).toBe(true);
    await fireEvent.press(screen.getByTestId('booking-confirm'));
    expect(callsTo('POST /v1/book')).toHaveLength(0);
    await act(async () => onlineManager.setOnline(true));
    expect(screen.queryByTestId('booking-offline')).toBeNull();
  });

  it('has nothing to book when the route is not in the results', async () => {
    seedResults(demoResponse({ recommendations: [] }));
    await open();
    expect(screen.getByTestId('booking-missing')).toBeTruthy();
    expect(screen.queryByTestId('booking-confirm')).toBeNull();
  });

  it('keeps the red label in Marathi', async () => {
    usePrefs.setState({ language: 'mr' });
    await open();
    expect(screen.getByTestId('demo-pay-label')).toHaveTextContent(/डेमो/);
  });
});
