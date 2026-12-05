// The public web demo (WEB_DEMO): the recorded sample answers fit the contract, its backend serves the whole
// flow, and what needs the live backend says so instead of failing.
import { fireEvent, screen } from '@testing-library/react-native';
import Ajv2020 from 'ajv/dist/2020';
import addFormats from 'ajv-formats';

import contract from '../../contracts/agents/final_response.json';
import { handleWebDemo, SAMPLES, STORE_KEY, webDemoTransport } from '@mocks/webDemo';

import { clearClients, renderScreen, seedTickets, signIn } from './helpers/app';

import config from '../app.config';
import PlanScreen from '@/app/(tabs)/(plan)/plan';
import Trip from '@/app/(tabs)/(trips)/trip/[bookingId]';
import { setTransport } from '@/api/client';
import type { TransportRequest } from '@/api/transport';
import { DemoBanner } from '@/components/DemoBanner';
import { SAMPLE_TRIPS } from '@/demo/samples';
import { usePlan } from '@/store/plan';
import { usePrefs } from '@/store/prefs';
import type { BookingResponse, City, FinalResponse, Language, OrchestratorInput } from '@/types';
import { storage } from '@/utils/storage';
import { DEMO_NOW } from '@/utils/time';

jest.mock('@/api/config', () => ({
  ...jest.requireActual<object>('@/api/config'),
  USE_MOCKS: true,
  WEB_DEMO: true,
}));
jest.mock('expo-router', () => ({
  router: { push: jest.fn(), back: jest.fn(), replace: jest.fn(), dismissTo: jest.fn(), canGoBack: () => true },
  useIsFocused: () => true,
  useLocalSearchParams: () => ({ bookingId: 'b_demo0001' }),
}));

const demo = webDemoTransport(0);
const seen: TransportRequest[] = [];
const call = async <T,>(method: TransportRequest['method'], path: string, body?: unknown) => {
  const response = await demo({ method, path, body, headers: {}, timeoutMs: 1000 });
  return { status: response.status, body: response.body as T };
};
const text = (words: string, language: Language = 'en'): OrchestratorInput => ({
  request_id: 'r_demotest',
  input_type: 'text',
  language_hint: language,
  user_location: { lat: 18.5913, lon: 73.7389 },
  now: DEMO_NOW,
  text: words,
});

beforeEach(async () => {
  await storage.removeItem(STORE_KEY);
  seen.length = 0;
  setTransport(async (request) => {
    seen.push(request);
    return demo(request);
  });
});
afterEach(() => {
  clearClients();
  setTransport(handleWebDemo);
});

describe('recorded samples', () => {
  const answers = Object.entries(SAMPLES).flatMap(([city, byLanguage]) =>
    Object.entries(byLanguage).map(([language, answer]) => [city, language, answer] as const),
  );

  it.each(answers)('%s in %s fits the final_response contract', (city, language, answer) => {
    const ajv = new Ajv2020({ strict: false, allErrors: true });
    addFormats(ajv);
    const validate = ajv.compile(contract);
    validate(answer);
    expect(validate.errors ?? []).toEqual([]);
    expect(answer.language).toBe(language);
    expect(answer.recommendations![0]!.journey.city).toBe(city);
    expect(answer.audio_url ?? null).toBeNull();
  });

  it('keeps the acceptance demo: Bus 125 first at Rs 35, Metro + auto removed as over budget', () => {
    const { recommendations, removed, explanation_text } = SAMPLES.pune.en;
    const best = recommendations![0]!;
    expect(best.journey.legs.map((leg) => leg.route_id).filter(Boolean)).toEqual(['PUN:125']);
    expect(best.metrics.total_cost_inr).toBe(35);
    expect(removed!.map((r) => r.reason)).toContain('over_budget');
    expect(explanation_text).toMatch(/Auto \+ Metro was removed/);
  });
});

describe('the web demo backend', () => {
  it.each(SAMPLE_TRIPS)('answers the sample trip $id', async ({ city, language, text: words }) => {
    const { body } = await call<FinalResponse>('POST', '/v1/plan', text(words, language));
    expect(body).toMatchObject({ status: 'ok', language, request_id: 'r_demotest' });
    expect(body.recommendations![0]!.journey.city).toBe(city);
  });

  it('answers a form by the city of its destination', async () => {
    const places: [City, number, number][] = [
      ['pune', 18.5293, 73.8568],
      ['mumbai', 19.0671, 72.8657],
      ['nashik', 19.94806, 73.84208],
    ];
    for (const [city, lat, lon] of places) {
      const { body } = await call<FinalResponse>('POST', '/v1/plan', {
        ...text(''),
        input_type: 'form',
        form: { origin: { name: 'a', lat, lon }, destination: { name: 'b', lat, lon }, depart_after: DEMO_NOW },
      });
      expect(body.recommendations![0]!.journey.city).toBe(city);
    }
  });

  it('asks which sample trip is meant when the words name none', async () => {
    const { body } = await call<FinalResponse>('POST', '/v1/plan', text('take me to the moon'));
    expect(body.status).toBe('clarify');
    expect(body.clarification_question).toMatch(/sample trips/);
  });

  it('books a demo ticket of any city, keeps it, and takes feedback', async () => {
    for (const city of ['pune', 'mumbai', 'nashik'] as const) {
      const journey_id = SAMPLES[city].en.recommendations![0]!.journey.journey_id;
      const made = await call<BookingResponse>('POST', '/v1/book', {
        journey_id,
        request_id: 'r_demotest',
        passengers: 2,
        payment_mode: 'demo',
      });
      expect(made.body).toMatchObject({ is_demo: true, journey_id, status: 'confirmed' });
      expect(made.body.phase).not.toBe('past');
      expect((await call('GET', `/v1/bookings/${made.body.booking_id}`)).body).toEqual(made.body);
    }
    // the ride taken the day before is there to be rated
    await call('POST', '/v1/feedback', { rating: { booking_id: 'b_demo0000', stars: 4 } });
    const { body } = await call<{ bookings: BookingResponse[] }>('GET', '/v1/bookings');
    expect(body.bookings).toHaveLength(4);
    expect(body.bookings[3]).toMatchObject({ booking_id: 'b_demo0000', phase: 'past', rated: true });
    expect(JSON.parse((await storage.getItem(STORE_KEY))!).bookings).toHaveLength(4);
  });

  it('turns voice off and hands out no alerts', async () => {
    expect((await call('GET', '/v1/config')).body).toMatchObject({ voice_enabled: false });
    expect((await call('GET', '/v1/alerts')).body).toEqual({ alerts: [] });
  });
});

describe('the web demo screens', () => {
  beforeEach(() => {
    signIn();
    usePrefs.setState({ language: 'en' });
    usePlan.getState().reset();
  });

  it('shows the sample-data banner', async () => {
    await renderScreen(<DemoBanner />);
    expect(screen.getByText('Demo with sample data — the full system runs with a live backend (see README)')).toBeTruthy();
  });

  it('offers the sample trips, and picking one sets its words, start and language', async () => {
    await renderScreen(<PlanScreen />);
    await fireEvent.press(screen.getByTestId('sample-pune-mr'));
    expect(usePlan.getState().text).toBe(SAMPLE_TRIPS[2]!.text);
    expect(usePlan.getState().origin?.name).toBe('Hinjewadi Phase 1');
    expect(usePrefs.getState().language).toBe('mr');
    expect(screen.queryByTestId('demo-time')).toBeNull();
    // the samples are for a fixed morning
    expect(usePlan.getInitialState().demoTime).toBe(true);
  });

  it('says voice is in the full version', async () => {
    await renderScreen(<PlanScreen />);
    await fireEvent.press(screen.getByText('Voice'));
    expect(screen.getByText('Available in the full version')).toBeTruthy();
    expect(screen.queryByTestId('voice-button')).toBeNull();
    expect(screen.queryByTestId('voice-check')).toBeNull();
  });

  it('says live alerts are in the full version, and does not ask for them', async () => {
    const made = await call<BookingResponse>('POST', '/v1/book', {
      journey_id: SAMPLES.pune.en.recommendations![0]!.journey.journey_id,
      request_id: 'r_demotest',
      passengers: 1,
      payment_mode: 'demo',
    });
    seedTickets(made.body);
    await renderScreen(<Trip />);
    expect(screen.getByText('Available in the full version')).toBeTruthy();
    expect(screen.queryByTestId('no-alerts')).toBeNull();
    expect(seen.filter((r) => r.path === '/v1/alerts')).toEqual([]);
  });
});

describe('the web demo build', () => {
  const saved = { ...process.env };
  afterEach(() => {
    process.env = { ...saved };
  });
  const build = () => config({ config: {} } as never);

  it('is static, on the mocks, under the base path', () => {
    process.env.WEB_DEMO = 'true';
    process.env.USE_MOCKS = '';
    process.env.WEB_BASE_URL = '/multimodal-transportation';
    expect(build()).toMatchObject({
      web: { output: 'static' },
      experiments: { baseUrl: '/multimodal-transportation' },
      extra: { webDemo: true, useMocks: true },
    });
  });

  it('changes nothing for the other builds', () => {
    delete process.env.WEB_DEMO;
    delete process.env.WEB_BASE_URL;
    const made = build();
    expect(made).toMatchObject({ web: { output: 'single' }, extra: { webDemo: false } });
    expect(made.experiments).toBeUndefined();
  });
});
