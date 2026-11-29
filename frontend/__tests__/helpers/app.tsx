// Shared set-up of the screen tests: providers, the mock backend (recording what is sent) and sample answers.
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { act, render, screen } from '@testing-library/react-native';
import type { ReactElement } from 'react';
import { SafeAreaProvider } from 'react-native-safe-area-context';

import config from '@mocks/fixtures/config.json';
import demo from '@mocks/fixtures/demo_final_response.json';
import { mockTransport } from '@mocks/handlers';

import '@/i18n';
import { setTransport } from '@/api/client';
import type { Transport } from '@/api/transport';
import { usePlan } from '@/store/plan';
import { usePrefs } from '@/store/prefs';
import { useSession } from '@/store/session';
import type { ConfigResponse, FinalResponse, OrchestratorInput, Recommendation } from '@/types';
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

export function mockBackend(options: {
  config?: Partial<ConfigResponse>;
  plan?: (request: OrchestratorInput) => FinalResponse;
} = {}) {
  sent.length = 0;
  const transport: Transport = async (request) => {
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

export async function renderScreen(element: ReactElement) {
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
  await act(async () => new Promise<void>((done) => setTimeout(done, 5)));
  return { ...result, screen };
}

export const clearClients = () => clients.splice(0).forEach((c) => c.clear());
