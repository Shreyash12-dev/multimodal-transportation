// Shared set-up of the screen tests: providers, the mock backend (recording what is sent) and sample answers.
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { act, render, screen } from '@testing-library/react-native';
import type { ReactElement } from 'react';
import { SafeAreaProvider } from 'react-native-safe-area-context';

import config from '@mocks/fixtures/config.json';
import demo from '@mocks/fixtures/demo_final_response.json';
import { mockTransport, resetMock } from '@mocks/handlers';

import '@/i18n';
import { setTransport } from '@/api/client';
import type { Transport, TransportRequest, TransportResponse } from '@/api/transport';
import { usePlan } from '@/store/plan';
import { usePrefs } from '@/store/prefs';
import { useSession } from '@/store/session';
import { useTrips } from '@/store/trips';
import type { BookingResponse, ConfigResponse, FinalResponse, OrchestratorInput, Recommendation } from '@/types';
import { DEMO_NOW } from '@/utils/time';

export const DEMO = demo as unknown as FinalResponse;
export const CONFIG = config as unknown as ConfigResponse;

/** A deep copy that a test may change. */
export const demoResponse = (change: Partial<FinalResponse> = {}): FinalResponse => ({
  ...(JSON.parse(JSON.stringify(DEMO)) as FinalResponse),
  ...change,
});

export const best = (response: FinalResponse = demoResponse()): Recommendation => response.recommendations![0]!;

/** The acceptance demo as the Form tab sends it. */
export const formRequest = (): OrchestratorInput => ({
  request_id: 'r_8f21',
  input_type: 'form',
  language_hint: 'en',
  user_location: { lat: 18.5913, lon: 73.7389 },
  now: DEMO_NOW,
  form: {
    origin: { name: 'Hinjewadi Phase 1', lat: 18.5913, lon: 73.7389 },
    destination: { name: 'COEP', lat: 18.5293, lon: 73.8568 },
    depart_after: DEMO_NOW,
    constraints: { max_cost_inr: 100, arrive_by: '2026-11-10T09:00:00+05:30', max_walk_m: 800 },
  },
});

export const textRequest = (): OrchestratorInput => ({
  request_id: 'r_8f21',
  input_type: 'text',
  language_hint: 'en',
  user_location: { lat: 18.5913, lon: 73.7389 },
  now: DEMO_NOW,
  text: 'Rs 100, college by 9 AM',
});

/** Plan requests sent through the mock backend. */
export const sent: OrchestratorInput[] = [];
/** Every request sent through the mock backend. */
export const calls: TransportRequest[] = [];

/** The requests of one kind, for example callsTo('POST /v1/book'). */
export const callsTo = (what: string) => calls.filter((c) => `${c.method} ${c.path}` === what);

export function mockBackend(options: {
  config?: Partial<ConfigResponse>;
  plan?: (request: OrchestratorInput) => FinalResponse;
  /** Answer a request in place of the mock handlers (undefined = let them). May throw. */
  handle?: (request: TransportRequest) => TransportResponse | undefined;
} = {}) {
  sent.length = 0;
  calls.length = 0;
  resetMock();
  const transport: Transport = async (request) => {
    calls.push(request);
    const own = options.handle?.(request);
    if (own) return own;
    if (request.path === '/v1/config') return { status: 200, body: { ...CONFIG, ...options.config } };
    if (request.path === '/v1/plan') {
      const body = request.body as OrchestratorInput;
      sent.push(body);
      if (options.plan) return { status: 200, body: options.plan(body) };
    }
    return mockTransport(0)(request);
  };
  setTransport(transport);
}

export const signIn = () =>
  useSession.setState({
    hydrated: true,
    session: { accessToken: 'a', refreshToken: 'b', userId: 'u_demo', demo: true },
  });

/** A booking of the demo's first route (Bus 125), as the backend answers it. */
export function demoBooking(change: Partial<BookingResponse> = {}): BookingResponse {
  const journey = best().journey;
  return {
    booking_id: 'b_test0001',
    status: 'confirmed',
    is_demo: true,
    ticket: {
      qr_payload: 'TKT|b_test0001|j_001',
      valid_from: '2026-11-10T07:30:00+05:30',
      valid_to: '2026-11-10T09:35:00+05:30',
    },
    total_cost_inr: 35,
    journey_id: journey.journey_id,
    request_id: 'r_8f21',
    passengers: 1,
    journey,
    phase: 'past',
    rated: false,
    ...change,
  };
}

/** Put bookings on the phone, as a booking or a fetched list would. */
export function seedTickets(...bookings: BookingResponse[]) {
  useTrips.getState().reset();
  useTrips.getState().saveBookings(bookings, {
    request: formRequest(),
    startName: 'Hinjewadi Phase 1',
    destinationName: 'COEP',
  });
}

/** Controls on screen that a screen reader could not name. */
export function unnamedControls(): string[] {
  const missing: string[] = [];
  const roles = ['button', 'switch', 'tab', 'link', 'image'];
  type Node = { type?: string; props?: Record<string, unknown>; children?: unknown[] | null } | string | null;
  const walk = (node: Node) => {
    if (!node || typeof node === 'string') return;
    const props = node.props ?? {};
    const role = props.accessibilityRole as string | undefined;
    if (role && roles.includes(role) && props.accessible !== false && !props.accessibilityLabel) {
      missing.push(`${role} ${String(props.testID ?? node.type)}`);
    }
    (node.children as Node[] | undefined)?.forEach(walk);
  };
  const tree = screen.toJSON() as Node | Node[];
  (Array.isArray(tree) ? tree : [tree]).forEach(walk);
  return missing;
}

/** Signed in, English, demo time, with the demo answer on screen. */
export function seedResults(response: FinalResponse = demoResponse(), request = formRequest()) {
  useSession.setState({
    hydrated: true,
    session: { accessToken: 'a', refreshToken: 'b', userId: 'u_demo', demo: true },
  });
  usePrefs.setState({ language: 'en' });
  usePlan.getState().reset();
  usePlan.setState({ demoTime: true, lastResults: response, lastResultsRequest: request });
}

const clients: QueryClient[] = [];

/** `settle`: how to let the first answers arrive; tests with fake timers advance them instead. */
export async function renderScreen(
  element: ReactElement,
  settle: () => Promise<unknown> = () => new Promise<void>((done) => setTimeout(done, 5)),
) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: Infinity } } });
  clients.push(client);
  const result = await render(
    <SafeAreaProvider
      initialMetrics={{
        frame: { x: 0, y: 0, width: 390, height: 844 },
        insets: { top: 0, left: 0, right: 0, bottom: 0 },
      }}
    >
      <QueryClientProvider client={client}>{element}</QueryClientProvider>
    </SafeAreaProvider>,
  );
  // let the queries that start on mount (config) answer
  await act(async () => {
    await settle();
  });
  return { ...result, screen };
}

export const clearClients = () => clients.splice(0).forEach((c) => c.clear());
