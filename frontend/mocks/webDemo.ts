// The public web demo's backend (WEB_DEMO): the mock handlers, with answers recorded from the project's own
// planner (mocks/samples/, written by tests/web_demo_samples.py) for Pune, Mumbai and Nashik in en, hi and
// mr. Bookings and saved preferences are kept in the browser, so a reload does not lose a ticket.
import type { Transport, TransportRequest, TransportResponse } from '@/api/transport';
import type {
  BookingRequest,
  BookingResponse,
  City,
  ConfigResponse,
  FeedbackRequest,
  FinalResponse,
  Language,
  OrchestratorInput,
  PlaceSuggestResponse,
  Preferences,
  Recommendation,
} from '@/types';
import { cityOf, CITY_STARTS } from '@/utils/geo';
import { storage } from '@/utils/storage';
import { DEMO_NOW } from '@/utils/time';

import config from './fixtures/config.json';
import clarify from './fixtures/final_response_clarify.json';
import places from './fixtures/place_suggestions.json';
import preferences from './fixtures/preferences.json';
import { mockTransport, ticketFor } from './handlers';
import mumbai from './samples/mumbai.json';
import nashik from './samples/nashik.json';
import pune from './samples/pune.json';

export const SAMPLES = { pune, mumbai, nashik } as unknown as Record<City, Record<Language, FinalResponse>>;

export const STORE_KEY = 'travel.webdemo';
const DELAY_MS = 600;

/** Words that name a sample trip. Pune comes last: "station" and the like belong to no city. */
const WORDS: [City, string[]][] = [
  ['mumbai', ['mumbai', 'bandra', 'bkc', 'andheri', 'मुंबई', 'बांद्रा', 'वांद्रे', 'अंधेरी', 'बीकेसी']],
  ['nashik', ['nashik', 'nasik', 'cbs', 'नासिक', 'नाशिक', 'सीबीएस']],
  ['pune', ['college', 'coep', 'hinjewadi', 'swargate', 'pune', 'कॉलेज', 'स्वारगेट', 'हिंजवडी', 'पुणे']],
];

const CLARIFY: Record<Language, string> = {
  en: 'This demo only knows its sample trips. Which one: college in Pune, Bandra Kurla Complex in Mumbai, or Nashik Road?',
  hi: 'इस डेमो में केवल नमूना यात्राएँ हैं। कौन-सी: पुणे में कॉलेज, मुंबई में बीकेसी, या नासिक रोड?',
  mr: 'या डेमोमध्ये फक्त नमुना प्रवास आहेत. कोणता: पुण्यातील कॉलेज, मुंबईतील बीकेसी, की नाशिक रोड?',
};

const place = (name: string, lat: number, lon: number, city: City, kind = 'landmark') => ({
  name,
  lat,
  lon,
  kind,
  city,
});

const PLACES: PlaceSuggestResponse['items'] = [
  ...(places as PlaceSuggestResponse).items,
  place(CITY_STARTS.pune.name!, CITY_STARTS.pune.lat, CITY_STARTS.pune.lon, 'pune'),
  place(CITY_STARTS.mumbai.name!, CITY_STARTS.mumbai.lat, CITY_STARTS.mumbai.lon, 'mumbai', 'station'),
  place('Bandra Kurla Complex', 19.0671, 72.8657, 'mumbai'),
  place(CITY_STARTS.nashik.name!, CITY_STARTS.nashik.lat, CITY_STARTS.nashik.lon, 'nashik', 'station'),
  place('Nashik Road Railway Station', 19.94806, 73.84208, 'nashik', 'station'),
];

interface DemoState {
  preferences: Preferences;
  bookings: BookingResponse[];
}

/** A ride already taken (the day before the demo morning) and not yet rated: the way into feedback. */
function pastRide(): BookingResponse {
  const best = SAMPLES.pune.en.recommendations![0]!;
  const yesterday = JSON.parse(JSON.stringify(best).replaceAll('2026-11-10', '2026-11-09')) as Recommendation;
  const body: BookingRequest = {
    journey_id: best.journey.journey_id,
    request_id: 'r_past0001',
    passengers: 1,
    payment_mode: 'demo',
  };
  return ticketFor(body, yesterday, 'b_demo0000', Date.parse(DEMO_NOW));
}

const fresh = (): DemoState => ({
  preferences: { ...(preferences as unknown as Preferences), language: 'en' },
  bookings: [pastRide()],
});

async function load(): Promise<DemoState> {
  try {
    const text = await storage.getItem(STORE_KEY);
    if (text) return JSON.parse(text) as DemoState;
  } catch {
    // storage blocked or damaged: start again
  }
  return fresh();
}

const save = (state: DemoState) => storage.setItem(STORE_KEY, JSON.stringify(state)).catch(() => undefined);

/** The city a request is about: the destination of a form, else the words. null = not a sample trip. */
export function sampleCity(body: OrchestratorInput): City | null {
  if (body.form) return cityOf(body.form.destination) ?? 'pune';
  const text = (body.text ?? '').toLowerCase();
  return WORDS.find(([, words]) => words.some((word) => text.includes(word)))?.[0] ?? null;
}

function plan(body: OrchestratorInput): FinalResponse {
  const language = body.language_hint ?? 'en';
  const city = sampleCity(body);
  if (!city) {
    return {
      ...(clarify as unknown as FinalResponse),
      request_id: body.request_id,
      language,
      clarification_question: CLARIFY[language],
    };
  }
  return { ...SAMPLES[city][language], request_id: body.request_id };
}

function offered(journeyId: string): Recommendation | undefined {
  for (const answers of Object.values(SAMPLES)) {
    const found = answers.en.recommendations?.find((r) => r.journey.journey_id === journeyId);
    if (found) return found;
  }
  return undefined;
}

const ok = (value: unknown): TransportResponse => ({ status: 200, body: value });
const notFound = (message: string): TransportResponse => ({
  status: 404,
  body: { error: { code: 'not_found', message }, request_id: 'r_demo0000' },
});

async function route(request: TransportRequest): Promise<TransportResponse> {
  const { method, path, body, query } = request;
  switch (`${method} ${path}`) {
    case 'GET /v1/config':
      return ok({ ...(config as unknown as ConfigResponse), voice_enabled: false });
    case 'GET /v1/places/suggest': {
      const q = String(query?.q ?? '')
        .trim()
        .toLowerCase();
      const college = q === 'college' || q === 'कॉलेज';
      return ok({ items: PLACES.filter((p) => (college ? p.kind === 'college' : p.name.toLowerCase().includes(q))) });
    }
    case 'POST /v1/plan':
      return ok(plan(body as OrchestratorInput));
    case 'GET /v1/me/preferences':
      return ok((await load()).preferences);
    case 'PUT /v1/me/preferences': {
      const state = await load();
      const next = body as Preferences;
      state.preferences = { ...next, saved_places: next.saved_places ?? state.preferences.saved_places };
      await save(state);
      return ok(state.preferences);
    }
    case 'DELETE /v1/me':
      await storage.removeItem(STORE_KEY).catch(() => undefined);
      return ok({ deleted: true });
    case 'POST /v1/book': {
      const wanted = body as BookingRequest;
      const option = offered(wanted.journey_id);
      if (!option) return notFound('This plan has expired. Please plan the trip again.');
      const state = await load();
      const again = state.bookings.find(
        (b) => b.request_id === wanted.request_id && b.journey_id === wanted.journey_id,
      );
      if (again) return ok(again);
      const id = `b_demo${String(state.bookings.length).padStart(4, '0')}`;
      const made = ticketFor(wanted, option, id, Date.parse(DEMO_NOW));
      state.bookings = [made, ...state.bookings];
      await save(state);
      return ok(made);
    }
    case 'GET /v1/bookings':
      return ok({ bookings: (await load()).bookings });
    case 'GET /v1/alerts':
      // Live alerts need the backend; the trip screen says so.
      return ok({ alerts: [] });
    case 'POST /v1/feedback': {
      const rated = (body as FeedbackRequest).rating?.booking_id;
      if (rated) {
        const state = await load();
        state.bookings = state.bookings.map((b) => (b.booking_id === rated ? { ...b, rated: true } : b));
        await save(state);
      }
      return ok({ feedback_saved: true });
    }
    default: {
      if (method === 'GET' && path.startsWith('/v1/bookings/')) {
        const id = path.slice('/v1/bookings/'.length);
        const found = (await load()).bookings.find((b) => b.booking_id === id);
        return found ? ok(found) : notFound('Booking not found');
      }
      // Login, tokens and the device token are as in the ordinary mocks.
      return mockTransport(0)(request);
    }
  }
}

export const webDemoTransport =
  (delayMs: number): Transport =>
  async (request) => {
    if (delayMs > 0) await new Promise((resolve) => setTimeout(resolve, delayMs));
    return route(request);
  };

export const handleWebDemo: Transport = webDemoTransport(DELAY_MS);
