// S12: the QR code, the validity, the watermark that is always there, and the copy that opens offline.
import AsyncStorage from '@react-native-async-storage/async-storage';
import { onlineManager } from '@tanstack/react-query';
import { act, screen, waitFor, within } from '@testing-library/react-native';
import { router, useLocalSearchParams } from 'expo-router';

import Ticket from '@/app/(tabs)/(trips)/ticket/[bookingId]';
import { ApiError } from '@/api/errors';
import { usePrefs } from '@/store/prefs';
import { useTrips } from '@/store/trips';
import type { BookingResponse, Language } from '@/types';

import { clearClients, demoBooking, mockBackend, renderScreen, seedTickets, signIn, unnamedControls } from './helpers/app';

jest.mock('expo-router', () => ({
  router: { push: jest.fn(), replace: jest.fn(), back: jest.fn(), dismissTo: jest.fn(), canGoBack: () => true },
  useLocalSearchParams: jest.fn(),
}));
const mockQr = jest.fn();
jest.mock('react-native-qrcode-svg', () => (props: Record<string, unknown>) => {
  mockQr(props);
  return null;
});

const serve = (booking: BookingResponse) =>
  mockBackend({
    handle: (r) => (r.path === `/v1/bookings/${booking.booking_id}` ? { status: 200, body: booking } : undefined),
  });
const offline = () =>
  mockBackend({
    handle: () => {
      throw new ApiError('offline', 'No internet connection');
    },
  });
const open = async (id = 'b_test0001') => {
  jest.mocked(useLocalSearchParams).mockReturnValue({ bookingId: id });
  await renderScreen(<Ticket />);
};
/** The watermark is hidden from screen readers (the badge says it), so look at hidden elements too. */
const watermark = () =>
  within(screen.getByTestId('ticket-watermark', { includeHiddenElements: true }))
    .getAllByText(/./, { includeHiddenElements: true })
    .map((node) => node.props.children);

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

describe('S12 Ticket', () => {
  it('shows the QR code of the payload, the id, the validity and the total', async () => {
    serve(demoBooking({ phase: 'active', passengers: 2, total_cost_inr: 70 }));
    await open();
    await screen.findByTestId('qr-ticket');
    expect(mockQr).toHaveBeenLastCalledWith(
      expect.objectContaining({ value: 'TKT|b_test0001|j_001', ecl: 'H' }),
    );
    expect(screen.getByLabelText('QR code for booking b_test0001')).toBeTruthy();
    expect(within(screen.getByTestId('ticket-id')).getByText('b_test0001')).toBeTruthy();
    expect(within(screen.getByTestId('ticket-from')).getByText('12 Nov 2026, 7:30 AM')).toBeTruthy();
    expect(within(screen.getByTestId('ticket-to')).getByText('12 Nov 2026, 9:35 AM')).toBeTruthy();
    expect(within(screen.getByTestId('ticket-cost')).getByText('₹70')).toBeTruthy();
    expect(screen.getByText('Demo ticket')).toBeTruthy();
    expect(screen.getByText('For demonstration only. Not valid for travel.')).toBeTruthy();
    expect(unnamedControls()).toEqual([]);
  });

  it.each<[string, Partial<BookingResponse>]>([
    ['an upcoming ticket', { phase: 'upcoming' }],
    ['a ticket in use', { phase: 'active' }],
    ['an expired ticket', { phase: 'past' }],
    ['a rated ride', { phase: 'past', rated: true }],
    ['a cancelled booking', { status: 'cancelled' }],
    // The app never trusts the flag to take the watermark off: every ticket is a demo ticket.
    ['an answer claiming it is not a demo', { is_demo: false }],
  ])('always writes DEMO TICKET across %s', async (_, change) => {
    serve(demoBooking(change));
    await open();
    await screen.findByTestId('qr-ticket');
    expect(watermark()).toEqual(['DEMO TICKET', 'DEMO TICKET', 'DEMO TICKET']);
  });

  it.each<[Language, string]>([
    ['hi', 'डेमो टिकट'],
    ['mr', 'डेमो तिकीट'],
  ])('keeps the English watermark in %s, with its own words between', async (language, words) => {
    usePrefs.setState({ language });
    serve(demoBooking());
    await open();
    await screen.findByTestId('qr-ticket');
    expect(watermark()).toEqual(['DEMO TICKET', words, 'DEMO TICKET']);
  });

  it('lies over the ticket and lets touches through', async () => {
    serve(demoBooking());
    await open();
    await screen.findByTestId('qr-ticket');
    const mark = screen.getByTestId('ticket-watermark', { includeHiddenElements: true });
    expect(mark.props.style).toMatchObject({ position: 'absolute', top: 0, bottom: 0, pointerEvents: 'none' });
  });

  it('saves the ticket on the phone when it is first seen', async () => {
    serve(demoBooking());
    await open();
    await screen.findByTestId('ticket-saved');
    await waitFor(async () =>
      expect(await AsyncStorage.getItem('travel.trips')).toContain('TKT|b_test0001|j_001'),
    );
  });

  it('opens a saved ticket without internet, watermark and all', async () => {
    seedTickets(demoBooking({ phase: 'active' }));
    offline();
    await act(async () => onlineManager.setOnline(false));
    await open();
    expect(screen.getByTestId('qr-ticket')).toBeTruthy();
    expect(screen.getByTestId('offline')).toBeTruthy();
    expect(screen.getByTestId('ticket-saved')).toBeTruthy();
    expect(mockQr).toHaveBeenLastCalledWith(expect.objectContaining({ value: 'TKT|b_test0001|j_001' }));
    expect(watermark()).toContain('DEMO TICKET');
  });

  it('keeps the saved ticket when the server cannot be reached', async () => {
    seedTickets(demoBooking());
    mockBackend({ handle: () => ({ status: 503, body: null }) });
    await open();
    expect(screen.getByTestId('qr-ticket')).toBeTruthy();
    expect(Object.keys(useTrips.getState().tickets)).toEqual(['b_test0001']);
  });

  it('says so when there is no saved copy to open offline', async () => {
    offline();
    await act(async () => onlineManager.setOnline(false));
    await open();
    expect(screen.getByTestId('ticket-missing')).toBeTruthy();
    expect(screen.getByText(/not saved on this phone/)).toBeTruthy();
  });

  it('drops a saved copy the server no longer knows', async () => {
    seedTickets(demoBooking());
    mockBackend({
      handle: () => ({ status: 404, body: { error: { code: 'not_found', message: 'Booking not found' } } }),
    });
    await open();
    await screen.findByTestId('ticket-missing');
    expect(screen.queryByTestId('qr-ticket')).toBeNull();
    expect(useTrips.getState().tickets).toEqual({});
  });

  it('leads to the trip, and to feedback once the ride is over', async () => {
    serve(demoBooking({ phase: 'past' }));
    await open();
    await screen.findByTestId('ticket-open-trip');
    expect(screen.getByTestId('ticket-rate')).toBeTruthy();
    expect(screen.getByText('Expired')).toBeTruthy();
    await act(async () => useTrips.getState().markStars('b_test0001', 5));
    expect(screen.queryByTestId('ticket-rate')).toBeNull();
    expect(router.push).not.toHaveBeenCalled();
  });
});

describe('the QR library', () => {
  it('draws a payload', async () => {
    const QRCode = jest.requireActual('react-native-qrcode-svg').default;
    await renderScreen(<QRCode value="TKT|b_test0001|j_001" size={208} ecl="H" testID="drawn" />);
    expect(screen.getByTestId('drawn')).toBeTruthy();
  });
});
