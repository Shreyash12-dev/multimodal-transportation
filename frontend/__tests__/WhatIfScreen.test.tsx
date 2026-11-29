// S10: the four departure times, and "Use this time" as a form request with the new depart_after.
import { fireEvent, screen, waitFor, within } from '@testing-library/react-native';
import { router } from 'expo-router';

import WhatIf from '@/app/(tabs)/(plan)/whatif';
import { usePlan } from '@/store/plan';
import { DEMO_NOW } from '@/utils/time';

import {
  clearClients,
  demoResponse,
  formRequest,
  renderScreen,
  seedResults,
  sent,
  textRequest,
  mockBackend,
} from './helpers/app';

jest.mock('expo-router', () => ({
  router: {
    push: jest.fn(),
    replace: jest.fn(),
    back: jest.fn(),
    dismissTo: jest.fn(),
    canGoBack: () => true,
  },
}));

const open = async () => {
  await renderScreen(<WhatIf />);
  await screen.findByTestId('whatif-option');
};
const option = () => within(screen.getByTestId('whatif-option'));

beforeEach(() => {
  jest.clearAllMocks();
  mockBackend();
  seedResults();
});
afterEach(clearClients);

describe('S10 What-if', () => {
  it('has a tab per departure time with its numbers, and the latest safe departure', async () => {
    await open();
    for (const label of ['Leave now', 'Leave +20 min', 'Peak', 'After peak']) {
      expect(screen.getByText(label)).toBeTruthy();
    }
    expect(option().getByText('7:40 AM')).toBeTruthy();
    expect(option().getByText('1 h 1 min')).toBeTruthy();
    expect(option().getByText('₹35')).toBeTruthy();
    expect(option().getByText('Medium crowd')).toBeTruthy();
    expect(screen.getByTestId('latest-safe')).toHaveTextContent('Latest safe departure 7:52 AM');
    // not calibrated: no p_on_time
    expect(screen.queryByTestId('whatif-on-time')).toBeNull();

    await fireEvent.press(screen.getByTestId('segment-3'));
    expect(option().getByText('10:30 AM')).toBeTruthy();
    expect(option().getByText('Low crowd')).toBeTruthy();
  });

  it('shows the on-time chance once calibrated', async () => {
    mockBackend({ config: { show_p_on_time: true } });
    await open();
    expect(await screen.findByTestId('whatif-on-time')).toHaveTextContent(/88%/);
  });

  it('"Use this time" plans again as a form with that departure and opens fresh Results', async () => {
    await open();
    await fireEvent.press(screen.getByTestId('segment-1'));
    await fireEvent.press(screen.getByTestId('use-time'));
    await waitFor(() => expect(router.dismissTo).toHaveBeenCalledWith('/results'));
    const before = formRequest();
    expect(sent).toEqual([
      {
        request_id: expect.stringMatching(/^r_[a-z0-9]{8}$/),
        input_type: 'form',
        language_hint: 'en',
        user_location: before.user_location,
        now: DEMO_NOW,
        form: { ...before.form, depart_after: '2026-11-10T08:00:00+05:30' },
      },
    ]);
    expect(sent[0]!.request_id).not.toBe(before.request_id);
    expect(usePlan.getState().lastResults!.request_id).toBe(sent[0]!.request_id);
    expect(usePlan.getState().lastResultsRequest).toEqual(sent[0]);
    expect(screen.queryByTestId('limits-lost')).toBeNull();
  });

  it('keeps the slider weights and the night choice', async () => {
    const weights = { time: 0.15, cost: 0.4, safety: 0.1, crowd: 0.1, walk: 0.15, on_time: 0.1 };
    seedResults(demoResponse(), { ...formRequest(), ui_overrides: { weights, night_mode: true } });
    await open();
    await fireEvent.press(screen.getByTestId('use-time'));
    await waitFor(() => expect(sent).toHaveLength(1));
    expect(sent[0]!.ui_overrides).toEqual({ weights, night_mode: true });
  });

  it('builds the form from the best journey after a typed request, and says the typed limits are not sent', async () => {
    seedResults(demoResponse(), textRequest());
    await open();
    expect(screen.getByTestId('limits-lost')).toBeTruthy();
    await fireEvent.press(screen.getByTestId('segment-2'));
    await fireEvent.press(screen.getByTestId('use-time'));
    await waitFor(() => expect(sent).toHaveLength(1));
    expect(sent[0]).toEqual({
      request_id: expect.any(String),
      input_type: 'form',
      language_hint: 'en',
      user_location: { lat: 18.5913, lon: 73.7389 },
      now: DEMO_NOW,
      form: {
        origin: { name: 'Hinjewadi Phase 1', lat: 18.5913, lon: 73.7389 },
        destination: { name: 'COEP', lat: 18.5293, lon: 73.8568 },
        depart_after: '2026-11-10T08:30:00+05:30',
        constraints: {},
      },
    });
  });

  it('stays open with Retry when the server cannot plan', async () => {
    mockBackend({
      plan: (request) => ({
        request_id: request.request_id,
        language: 'en',
        status: 'error',
        explanation_text: 'Try again in a minute.',
        latency_ms: 1,
      }),
    });
    await open();
    await fireEvent.press(screen.getByTestId('use-time'));
    expect(await screen.findByText('Try again in a minute.')).toBeTruthy();
    expect(router.dismissTo).not.toHaveBeenCalled();
  });

  it('says so when there are no other times', async () => {
    seedResults(demoResponse({ what_if: [] }));
    await renderScreen(<WhatIf />);
    expect(screen.getByText('There are no other departure times for these results.')).toBeTruthy();
  });
});
