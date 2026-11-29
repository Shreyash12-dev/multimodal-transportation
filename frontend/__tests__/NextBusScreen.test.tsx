// S09: the decision banner in both cases, its wording, and the two buttons.
import { act, fireEvent, screen, within } from '@testing-library/react-native';
import { router, useLocalSearchParams } from 'expo-router';

import NextBus from '@/app/(tabs)/(plan)/nextbus';
import { usePrefs } from '@/store/prefs';
import type { NextBusAdvice } from '@/types';

import { clearClients, demoResponse, renderScreen, seedResults, mockBackend } from './helpers/app';

jest.mock('expo-router', () => ({
  router: { push: jest.fn(), replace: jest.fn(), back: jest.fn(), canGoBack: () => true },
  useLocalSearchParams: jest.fn(() => ({})),
}));

const advice = (change: Partial<NextBusAdvice>): NextBusAdvice => ({
  ...demoResponse().next_bus_advice!,
  ...change,
});

/** A response whose advice and warnings the test chooses. */
const show = async (
  change: Partial<NextBusAdvice>,
  { warnings = [] as string[], showOnTime = false } = {},
) => {
  mockBackend({ config: { show_p_on_time: showOnTime } });
  seedResults(demoResponse({ next_bus_advice: advice(change), warnings }));
  await renderScreen(<NextBus />);
  await screen.findByTestId('next-bus-decision');
};

const banner = () => within(screen.getByTestId('next-bus-decision'));
const footerOrder = () =>
  screen.getAllByTestId(/^(take|wait)-bus$/).map((node) => node.props.testID as string);

beforeEach(() => jest.clearAllMocks());
afterEach(clearClients);

describe('S09 Next-bus advisor', () => {
  it('says "Take this bus" with the reason, and lists the buses', async () => {
    await show({ decision: 'take_now', reason_code: 'first_bus_not_crowded', extra_wait_min: 0 });
    expect(banner().getByText('Take this bus')).toBeTruthy();
    expect(banner().getByText('This bus is not very crowded.')).toBeTruthy();
    expect(banner().queryByText('Schedule based')).toBeNull();
    const buses = screen.getAllByTestId('bus');
    expect(buses).toHaveLength(3);
    const first = within(buses[0]!);
    expect(first.getByText('Arrives in 10 min')).toBeTruthy();
    expect(first.getByText('Medium crowd')).toBeTruthy();
    expect(first.getByText('Seat chance 40%')).toBeTruthy();
    // crowd and seat chance each carry the tag
    expect(first.getAllByLabelText('Estimate')).toHaveLength(2);
    expect(footerOrder()).toEqual(['take-bus', 'wait-bus']);
  });

  it('says "Wait N more minutes" and puts waiting first', async () => {
    await show({ decision: 'wait', reason_code: 'next_bus_less_crowded', extra_wait_min: 8 });
    expect(banner().getByText('Wait 8 more minutes')).toBeTruthy();
    expect(banner().getByText('The next bus is less crowded.')).toBeTruthy();
    expect(footerOrder()).toEqual(['wait-bus', 'take-bus']);
  });

  it.each<[string, Partial<NextBusAdvice>, string[]]>([
    ['reason estimate_from_schedule', { reason_code: 'estimate_from_schedule' }, []],
    ['warning live_bus_missing', { reason_code: 'wait_too_long' }, ['live_bus_missing']],
  ])('words it softly and tags it with %s', async (_, change, warnings) => {
    await show({ decision: 'take_now', ...change }, { warnings });
    expect(banner().getByText('By the timetable, take this bus')).toBeTruthy();
    expect(banner().getByText('Schedule based')).toBeTruthy();
  });

  it('words a schedule-based wait softly too', async () => {
    await show({ decision: 'wait', extra_wait_min: 15, reason_code: 'estimate_from_schedule' });
    expect(banner().getByText('By the timetable, you could wait 15 more minutes')).toBeTruthy();
  });

  it('gives an unknown reason a general sentence', async () => {
    await show({ reason_code: 'something_new' });
    expect(banner().getByText('Based on the current estimates.')).toBeTruthy();
  });

  it('keeps the on-time chance hidden until it is calibrated', async () => {
    await show({ p_on_time_if_wait: 0.7 });
    expect(screen.queryByTestId('if-wait')).toBeNull();
  });

  it('shows the on-time chance when waiting once calibrated', async () => {
    await show({ p_on_time_if_wait: 0.7 }, { showOnTime: true });
    expect(await screen.findByText('If you wait: on time 70%')).toBeTruthy();
  });

  it('shows at most four buses', async () => {
    const one = demoResponse().next_bus_advice!.buses[0]!;
    await show({ buses: Array.from({ length: 6 }, (_, i) => ({ ...one, trip_id: `t${i}` })) });
    expect(screen.getAllByTestId('bus')).toHaveLength(4);
  });

  it('Take this bus opens the route; from the route screen it only closes', async () => {
    await show({});
    await fireEvent.press(screen.getByTestId('take-bus'));
    expect(router.replace).toHaveBeenCalledWith('/route/j_001');
    jest.mocked(useLocalSearchParams).mockReturnValue({ from: 'route' });
    await renderScreen(<NextBus />);
    await fireEvent.press(screen.getAllByTestId('take-bus').at(-1)!);
    expect(router.back).toHaveBeenCalledTimes(1);
    jest.mocked(useLocalSearchParams).mockReturnValue({});
  });

  it('Wait for next closes; with no later bus it is off', async () => {
    await show({});
    await fireEvent.press(screen.getByTestId('wait-bus'));
    expect(router.back).toHaveBeenCalled();
    await act(async () => seedResults(demoResponse({ next_bus_advice: advice({ buses: [advice({}).buses[0]!] }) })));
    expect(screen.getByTestId('wait-bus').props.accessibilityState.disabled).toBe(true);
  });

  it('speaks Marathi', async () => {
    await show({ decision: 'wait', extra_wait_min: 15, reason_code: 'estimate_from_schedule' });
    await act(async () => usePrefs.getState().setLanguage('mr'));
    expect(banner().getByText('वेळापत्रकानुसार तुम्ही आणखी १५ मिनिटे थांबू शकता')).toBeTruthy();
    expect(screen.getByText('येण्यास १० मिनिटे बाकी')).toBeTruthy();
    await act(async () => usePrefs.getState().setLanguage('en'));
  });

  it('says there is no advice when there is none', async () => {
    mockBackend();
    seedResults(demoResponse({ next_bus_advice: null }));
    await renderScreen(<NextBus />);
    expect(screen.getByText('There is no next-bus advice for these results.')).toBeTruthy();
  });
});
