// Phase 15: the app follows the city the user is in (Pune, Mumbai or Nashik).
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react-native';
import * as Location from 'expo-location';
import { router } from 'expo-router';
import { SafeAreaProvider } from 'react-native-safe-area-context';

import { mockTransport, resetMock } from '@mocks/handlers';

import '@/i18n';
import { setTransport } from '@/api/client';
import type { Transport } from '@/api/transport';
import PlanScreen from '@/app/(tabs)/(plan)/plan/index';
import { CITY_EXAMPLES, DEMO_SENTENCE } from '@/i18n/content';
import { usePlan } from '@/store/plan';
import { usePrefs } from '@/store/prefs';
import { useSession } from '@/store/session';
import { useTrips } from '@/store/trips';
import type { City, Language, OrchestratorInput } from '@/types';
import { CITY_STARTS, cityOf, detectCity, FALLBACK_CITIES } from '@/utils/geo';

jest.mock('expo-router', () => ({ router: { push: jest.fn(), replace: jest.fn() } }));

const ANDHERI = { lat: 19.1197, lon: 72.8464 };
const BKC = { name: 'Bandra Kurla Complex', lat: 19.0671, lon: 72.8657 };
const CBS = { lat: 20.0, lon: 73.7808 };
const COEP = { name: 'COEP', lat: 18.5293, lon: 73.8568 };
const DELHI = { lat: 28.61, lon: 77.2 };

const plans: OrchestratorInput[] = [];
const transport: Transport = async (request) => {
  if (request.path === '/v1/plan') plans.push(request.body as OrchestratorInput);
  return mockTransport(0)(request);
};
const clients: QueryClient[] = [];

function gps(point: { lat: number; lon: number } | null) {
  jest
    .mocked(Location.getForegroundPermissionsAsync)
    .mockResolvedValue({ granted: point !== null } as Location.LocationPermissionResponse);
  jest
    .mocked(Location.getCurrentPositionAsync)
    .mockResolvedValue({ coords: { latitude: point?.lat, longitude: point?.lon } } as Location.LocationObject);
}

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
  await screen.findByTestId('demo-time');
}

beforeEach(() => {
  plans.length = 0;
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
  gps(null);
});

afterEach(() => clients.splice(0).forEach((c) => c.clear()));

describe('city detection', () => {
  it('knows the three boxes, with Kalyan and Bhayandar in Mumbai', () => {
    expect(cityOf({ lat: 19.2355, lon: 73.1302 })).toBe('mumbai');
    expect(cityOf({ lat: 19.311, lon: 72.853 })).toBe('mumbai');
    expect(cityOf(CBS)).toBe('nashik');
    expect(cityOf(DELHI)).toBeNull();
  });

  it('takes the first point that lies in a city, else Pune', () => {
    expect(detectCity([null, ANDHERI, COEP])).toBe('mumbai');
    expect(detectCity([DELHI, CBS])).toBe('nashik');
    expect(detectCity([null, DELHI])).toBe('pune');
  });

  it('has a start point inside each city and three examples per city', () => {
    for (const { city } of FALLBACK_CITIES) {
      expect(cityOf(CITY_STARTS[city])).toBe(city);
      expect(CITY_EXAMPLES[city].map((e) => e.language)).toEqual<Language[]>(['en', 'hi', 'mr']);
    }
    expect(CITY_EXAMPLES.pune[0]!.text).toBe(DEMO_SENTENCE);
    for (const city of ['mumbai', 'nashik'] as City[]) {
      expect(CITY_EXAMPLES[city][1]!.text).toMatch(/[ऀ-ॿ]/);
    }
  });
});

describe('S05 in Mumbai and Nashik', () => {
  it('offers Mumbai examples and sends the phone position', async () => {
    gps(ANDHERI);
    await open();
    await waitFor(() => expect(screen.getByText(CITY_EXAMPLES.mumbai[0]!.text)).toBeTruthy());
    await fireEvent.press(screen.getByTestId('example-en'));
    await fireEvent.press(screen.getByTestId('plan-send'));
    await waitFor(() => expect(plans).toHaveLength(1));
    expect(plans[0]).toMatchObject({ user_location: ANDHERI, text: CITY_EXAMPLES.mumbai[0]!.text });
  });

  it('offers Nashik examples from the Nashik position', async () => {
    gps(CBS);
    await open();
    await waitFor(() => expect(screen.getByText(CITY_EXAMPLES.nashik[2]!.text)).toBeTruthy());
  });

  it('starts at the destination city point when there is no location', async () => {
    usePlan.getState().pickPlace('destination', BKC);
    await open();
    expect(screen.getByTestId('location-fallback').props.children).toContain('Andheri Station');
    await fireEvent.press(screen.getByTestId('segment-form'));
    await fireEvent.press(screen.getByTestId('plan-send'));
    await waitFor(() => expect(plans).toHaveLength(1));
    expect(plans[0]).toMatchObject({ form: { origin: CITY_STARTS.mumbai, destination: BKC } });
  });

  it('stops a form trip between two cities with a clear message', async () => {
    gps(ANDHERI);
    usePlan.getState().pickPlace('destination', COEP);
    await open();
    await fireEvent.press(screen.getByTestId('segment-form'));
    await screen.findByTestId('cross-city');
    expect(screen.getByText('Choose a start and destination in the same city.')).toBeTruthy();
    expect(screen.getByTestId('plan-send').props.accessibilityState.disabled).toBe(true);
    // Typed requests carry no destination from this screen, so chat stays open.
    await fireEvent.press(screen.getByTestId('segment-text'));
    expect(screen.queryByTestId('cross-city')).toBeNull();
  });

  it('says what is covered when the phone is outside the three cities', async () => {
    gps(DELHI);
    await open();
    await screen.findByTestId('outside');
    expect(screen.getByText('We cover Pune, Mumbai and Nashik.')).toBeTruthy();
  });
});
