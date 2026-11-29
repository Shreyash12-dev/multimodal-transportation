// S05 end to end on the mock handlers: what the screen actually sends to /v1/plan.
import { onlineManager, QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react-native';
import { router } from 'expo-router';
import { SafeAreaProvider } from 'react-native-safe-area-context';

import { mockTransport, resetMock } from '@mocks/handlers';

import '@/i18n';
import { setTransport } from '@/api/client';
import { ApiError } from '@/api/errors';
import type { Transport } from '@/api/transport';
import PlanScreen from '@/app/(tabs)/(plan)/plan/index';
import { DEMO_SENTENCE } from '@/i18n/content';
import { usePlan } from '@/store/plan';
import { usePrefs } from '@/store/prefs';
import { useSession } from '@/store/session';
import { useTrips } from '@/store/trips';
import type { OrchestratorInput } from '@/types';
import { DEMO_NOW } from '@/utils/time';

jest.mock('expo-router', () => ({ router: { push: jest.fn(), replace: jest.fn() } }));

const plans: OrchestratorInput[] = [];
let failNext = false;

const transport: Transport = async (request) => {
  if (request.path === '/v1/plan') {
    plans.push(request.body as OrchestratorInput);
    if (failNext) {
      failNext = false;
      throw new ApiError('timeout', 'slow');
    }
  }
  return mockTransport(0)(request);
};

const clients: QueryClient[] = [];

async function open() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: Infinity } } });
  clients.push(client);
  await render(
    <SafeAreaProvider
      initialMetrics={{
        frame: { x: 0, y: 0, width: 390, height: 844 },
        insets: { top: 0, left: 0, right: 0, bottom: 0 },
      }}
    >
      <QueryClientProvider client={client}>
        <PlanScreen />
      </QueryClientProvider>
    </SafeAreaProvider>,
  );
  // config has arrived once the developer switch is there
  await screen.findByTestId('demo-time');
}

beforeEach(() => {
  plans.length = 0;
  failNext = false;
  jest.mocked(router.push).mockClear();
  setTransport(transport);
  useSession.setState({
    hydrated: true,
    session: { accessToken: 'a', refreshToken: 'b', userId: 'u_demo', demo: true },
  });
  usePrefs.setState({ language: 'en', maxWalkM: 800, nightMode: 'auto' });
  usePlan.getState().reset();
  usePlan.setState({ demoTime: true });
  useTrips.getState().reset();
  resetMock();
});

afterEach(() => clients.splice(0).forEach((c) => c.clear()));

describe('S05 Plan', () => {
  it('sends the demo sentence as a text request, from the fallback origin', async () => {
    await open();
    await fireEvent.press(screen.getByTestId('example-en'));
    await fireEvent.press(screen.getByTestId('plan-send'));
    await waitFor(() => expect(router.push).toHaveBeenCalledWith('/results'));
    expect(plans).toEqual([
      {
        request_id: expect.stringMatching(/^r_[a-z0-9]{8}$/),
        input_type: 'text',
        language_hint: 'en',
        user_location: { lat: 18.5913, lon: 73.7389 },
        now: DEMO_NOW,
        text: DEMO_SENTENCE,
      },
    ]);
  });

  it('asks for text before sending', async () => {
    await open();
    await fireEvent.press(screen.getByTestId('plan-send'));
    expect(screen.getByTestId('plan-problem')).toBeTruthy();
    expect(plans).toHaveLength(0);
  });

  it('sends the form with the chips and the saved walking limit', async () => {
    usePlan.getState().pickPlace('destination', { name: 'COEP', lat: 18.5293, lon: 73.8568 });
    usePlan.getState().setChips({ maxCostInr: 100, arriveBy: '09:00' });
    await open();
    await fireEvent.press(screen.getByTestId('segment-form'));
    await fireEvent.press(screen.getByTestId('plan-send'));
    await waitFor(() => expect(plans).toHaveLength(1));
    expect(plans[0]).toMatchObject({
      input_type: 'form',
      form: {
        origin: { name: 'Hinjewadi Phase 1', lat: 18.5913, lon: 73.7389 },
        destination: { name: 'COEP', lat: 18.5293, lon: 73.8568 },
        depart_after: DEMO_NOW,
        constraints: { max_cost_inr: 100, arrive_by: '2026-11-10T09:00:00+05:30', max_walk_m: 800 },
      },
    });
    expect(plans[0]).not.toHaveProperty('ui_overrides');
    expect(plans[0]).not.toHaveProperty('text');
  });

  it('sends weights only after the sliders were used', async () => {
    await open();
    await fireEvent.press(screen.getByTestId('weights-button'));
    await fireEvent.press(screen.getByTestId('preset-cheapest'));
    await fireEvent.press(screen.getByTestId('weights-done'));
    await fireEvent.press(screen.getByTestId('example-en'));
    await fireEvent.press(screen.getByTestId('plan-send'));
    await waitFor(() => expect(plans).toHaveLength(1));
    expect(plans[0]!.ui_overrides?.weights?.cost).toBe(0.4);
  });

  it('shows the question and answers it with the same request_id', async () => {
    await open();
    await fireEvent.changeText(screen.getByTestId('chat-input'), 'take me somewhere');
    await fireEvent.press(screen.getByTestId('plan-send'));
    await screen.findByTestId('clarify');
    expect(screen.getByText('Where do you want to go?')).toBeTruthy();
    await fireEvent.changeText(screen.getByTestId('clarify-answer'), 'COEP');
    await fireEvent.press(screen.getByTestId('clarify-reply'));
    await waitFor(() => expect(plans).toHaveLength(2));
    expect(plans[1]).toMatchObject({ input_type: 'text', text: 'COEP', request_id: plans[0]!.request_id });
    await waitFor(() => expect(router.push).toHaveBeenCalledWith('/results'));
  });

  it('keeps the request_id when the user switches to the form', async () => {
    usePlan.getState().pickPlace('destination', { name: 'COEP', lat: 18.5293, lon: 73.8568 });
    await open();
    await fireEvent.changeText(screen.getByTestId('chat-input'), 'take me somewhere');
    await fireEvent.press(screen.getByTestId('plan-send'));
    await fireEvent.press(await screen.findByTestId('clarify-form'));
    await fireEvent.press(screen.getByTestId('plan-send'));
    await waitFor(() => expect(plans).toHaveLength(2));
    expect(plans[1]).toMatchObject({ input_type: 'form', request_id: plans[0]!.request_id });
  });

  it('offers Retry (same request_id) and the sliders after a failure', async () => {
    failNext = true;
    await open();
    await fireEvent.press(screen.getByTestId('example-en'));
    await fireEvent.press(screen.getByTestId('plan-send'));
    await screen.findByTestId('plan-error');
    expect(screen.getByText('The server did not answer in time.')).toBeTruthy();
    expect(screen.getByTestId('plan-sliders')).toBeTruthy();
    await fireEvent.press(screen.getByTestId('plan-retry'));
    await waitFor(() => expect(router.push).toHaveBeenCalledWith('/results'));
    expect(plans.map((p) => p.request_id)).toEqual([plans[0]!.request_id, plans[0]!.request_id]);
  });

  it('keeps Send off and offers the last results without internet', async () => {
    await open();
    usePlan.getState().answered({ status: 'ok', request_id: 'r_old', language: 'en', latency_ms: 1 });
    await act(async () => onlineManager.setOnline(false));
    expect(screen.getByTestId('offline')).toBeTruthy();
    expect(screen.getByText('Show last results')).toBeTruthy();
    expect(screen.getByTestId('plan-send').props.accessibilityState.disabled).toBe(true);
    await act(async () => onlineManager.setOnline(true));
    expect(screen.queryByTestId('offline')).toBeNull();
  });

  it('swaps start and destination', async () => {
    await open();
    expect(screen.getByTestId('swap-places').props.accessibilityState.disabled).toBe(true);
    await act(async () => usePlan.getState().pickPlace('destination', { name: 'COEP', lat: 18.5293, lon: 73.8568 }));
    await fireEvent.press(screen.getByTestId('swap-places'));
    // "My location" (here the fallback point) becomes the destination.
    expect(usePlan.getState().origin?.name).toBe('COEP');
    expect(usePlan.getState().destination?.name).toBe('Hinjewadi Phase 1');
    await fireEvent.press(screen.getByTestId('swap-places'));
    // Swapping back restores "My location" as the start.
    expect(usePlan.getState().origin).toBeNull();
    expect(usePlan.getState().destination?.name).toBe('COEP');
  });

  it('refuses points outside the three cities', async () => {
    usePlan.getState().pickPlace('destination', { name: 'Delhi', lat: 28.61, lon: 77.2 });
    await open();
    expect(screen.getByTestId('outside')).toBeTruthy();
    expect(screen.getByText('We cover Pune, Mumbai and Nashik.')).toBeTruthy();
    expect(screen.getByTestId('plan-send').props.accessibilityState.disabled).toBe(true);
  });

  it('asks to rate the last ride until something was sent for it', async () => {
    await open();
    // The mock account has one finished ride without feedback.
    await screen.findByTestId('rate-banner');
    await fireEvent.press(screen.getByTestId('rate-action'));
    expect(router.push).toHaveBeenCalledWith('/feedback/b_5531', { withAnchor: true });
    await act(async () => useTrips.getState().markStars('b_5531', 4));
    expect(screen.queryByTestId('rate-banner')).toBeNull();
  });
});
