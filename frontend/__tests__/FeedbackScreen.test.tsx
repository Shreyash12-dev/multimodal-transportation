// S14: two taps send a crowd answer, with nothing in it that says who sent it.
import { onlineManager } from '@tanstack/react-query';
import { act, fireEvent, screen, waitFor } from '@testing-library/react-native';
import { useLocalSearchParams } from 'expo-router';

import Feedback from '@/app/(tabs)/(trips)/feedback/[bookingId]';
import { usePrefs } from '@/store/prefs';
import { useTrips } from '@/store/trips';
import type { BookingResponse, FeedbackRequest, Leg } from '@/types';

import { callsTo, clearClients, demoBooking, mockBackend, renderScreen, signIn, unnamedControls } from './helpers/app';

jest.mock('expo-router', () => ({
  router: { push: jest.fn(), replace: jest.fn(), back: jest.fn(), dismissTo: jest.fn(), canGoBack: () => true },
  useLocalSearchParams: jest.fn(),
}));

let failures = 0;
const serve = (booking: BookingResponse = demoBooking()) =>
  mockBackend({
    handle: (r) => {
      if (r.path === `/v1/bookings/${booking.booking_id}`) return { status: 200, body: booking };
      if (r.path === '/v1/feedback') {
        if (failures > 0) {
          failures -= 1;
          return { status: 500, body: null };
        }
        return { status: 200, body: { feedback_saved: true } };
      }
      return undefined;
    },
  });
const open = async () => {
  jest.mocked(useLocalSearchParams).mockReturnValue({ bookingId: 'b_test0001' });
  await renderScreen(<Feedback />);
};
const posted = () => callsTo('POST /v1/feedback').map((c) => c.body as FeedbackRequest);
const press = (testID: string) => fireEvent.press(screen.getByTestId(testID));

beforeEach(() => {
  failures = 0;
  signIn();
  usePrefs.setState({ language: 'en' });
  useTrips.getState().reset();
});
afterEach(async () => {
  await act(async () => onlineManager.setOnline(true));
  clearClients();
});

describe('S14 Crowd feedback', () => {
  it('shows one card per bus leg, with the four answers', async () => {
    serve();
    await open();
    await screen.findByTestId('crowd-l2');
    // the walks of the trip have no card
    expect(screen.queryByTestId('crowd-l1')).toBeNull();
    expect(screen.getByText('Bus 125')).toBeTruthy();
    for (const label of ['Empty', 'Seats available', 'Standing', 'Packed']) {
      expect(screen.getByLabelText(label)).toBeTruthy();
    }
    expect(screen.queryByTestId('board-yes-l2')).toBeNull();
    expect(unnamedControls()).toEqual([]);
  });

  it('sends the answer in two taps, with exactly the five fields and nothing personal', async () => {
    serve();
    await open();
    await screen.findByTestId('crowd-l2');
    await press('tap-l2-Packed');
    expect(posted()).toHaveLength(0);
    await press('board-yes-l2');
    await screen.findByTestId('crowd-sent-l2');

    expect(posted()).toEqual([
      {
        feedback: {
          route_id: 'PUN:125',
          stop_id: 'PUN:S_2231',
          time: '2026-11-12T07:50:00+05:30',
          crowd: 'Packed',
          could_board: true,
        },
      },
    ]);
    const text = JSON.stringify(posted());
    for (const personal of ['user', 'phone', 'name', 'lat', 'lon', 'booking', 'u_demo', 'Hinjewadi']) {
      expect([personal, text.includes(personal)]).toEqual([personal, false]);
    }
    expect(screen.getByText('Thank you. You answered: Packed.')).toBeTruthy();
    expect(screen.queryByTestId('tap-l2-Packed')).toBeNull();
    expect(useTrips.getState().feedback['b_test0001']).toEqual({
      legs: { l2: { crowd: 'Packed', could_board: true } },
    });
  });

  it.each(['Empty', 'Seats', 'Standing', 'Packed'] as const)('sends %s as the contract names it', async (crowd) => {
    serve();
    await open();
    await screen.findByTestId('crowd-l2');
    await press(`tap-l2-${crowd}`);
    await press('board-no-l2');
    await waitFor(() => expect(posted()).toHaveLength(1));
    expect(posted()[0]!.feedback).toMatchObject({ crowd, could_board: false });
  });

  it('sends chosen stars with the crowd answer, once', async () => {
    serve();
    await open();
    await screen.findByTestId('crowd-l2');
    await press('star-4');
    await press('tap-l2-Seats');
    await press('board-yes-l2');
    await screen.findByTestId('rated');
    expect(posted()).toHaveLength(1);
    expect(posted()[0]!.rating).toEqual({ booking_id: 'b_test0001', stars: 4 });
    expect(screen.getByText('You rated this trip 4 of 5.')).toBeTruthy();
    expect(screen.queryByTestId('send-rating')).toBeNull();
  });

  it('can send the rating alone', async () => {
    serve();
    await open();
    await screen.findByTestId('rating');
    await press('star-2');
    await press('send-rating');
    await screen.findByTestId('rated');
    expect(posted()).toEqual([{ rating: { booking_id: 'b_test0001', stars: 2 } }]);
  });

  it('never rates a trip the server already has a rating for', async () => {
    serve(demoBooking({ rated: true }));
    await open();
    await screen.findByTestId('rated-before');
    expect(screen.queryByTestId('star-5')).toBeNull();
    await press('tap-l2-Empty');
    await press('board-yes-l2');
    await waitFor(() => expect(posted()).toHaveLength(1));
    expect(posted()[0]).not.toHaveProperty('rating');
  });

  it('keeps the answer for a retry when sending fails', async () => {
    failures = 1;
    serve();
    await open();
    await screen.findByTestId('crowd-l2');
    await press('tap-l2-Standing');
    await press('board-no-l2');
    await screen.findByTestId('feedback-error');
    expect(useTrips.getState().feedback).toEqual({});
    await press('feedback-retry');
    await screen.findByTestId('crowd-sent-l2');
    expect(posted()).toHaveLength(2);
    expect(posted()[1]).toEqual(posted()[0]);
  });

  it('cannot send without internet', async () => {
    serve();
    await open();
    await screen.findByTestId('crowd-l2');
    await act(async () => onlineManager.setOnline(false));
    expect(screen.getByText('Sending needs internet.')).toBeTruthy();
    expect(screen.getByTestId('tap-l2-Empty').props.accessibilityState.disabled).toBe(true);
    await press('tap-l2-Empty');
    expect(screen.queryByTestId('board-yes-l2')).toBeNull();
    expect(posted()).toHaveLength(0);
  });

  it('asks no crowd question for a trip without a bus', async () => {
    const booking = demoBooking();
    const walk = booking.journey!.legs[0] as Leg;
    serve({ ...booking, journey: { ...booking.journey!, legs: [walk] } });
    await open();
    await screen.findByTestId('no-bus');
    expect(screen.getByTestId('rating')).toBeTruthy();
  });
});
