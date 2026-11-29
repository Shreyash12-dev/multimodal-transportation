// Mock backend (Frontend Guide golden rule 1): answers every endpoint from the backend's own fixtures.
// Switched on with USE_MOCKS=true (`npm run mock`). Login: any phone number, OTP 123456.
import type { Transport, TransportRequest, TransportResponse } from '@/api/transport';
import type {
  BookingResponse,
  BookingsResponse,
  ConfigResponse,
  FinalResponse,
  OrchestratorInput,
  PlaceSuggestResponse,
  Preferences,
  TokenResponse,
  VoiceUploadResponse,
} from '@/types';

import alerts from './fixtures/alerts.json';
import tokens from './fixtures/auth_tokens.json';
import booking from './fixtures/booking.json';
import bookings from './fixtures/bookings.json';
import config from './fixtures/config.json';
import demoPlan from './fixtures/demo_final_response.json';
import clarifyPlan from './fixtures/final_response_clarify.json';
import places from './fixtures/place_suggestions.json';
import preferences from './fixtures/preferences.json';
import voice from './fixtures/voice_upload.json';

export const MOCK_OTP = '123456';
const DELAY_MS = 600;

const CLARIFY: Record<string, string> = {
  en: 'Where do you want to go?',
  hi: 'आपको कहाँ जाना है?',
  mr: 'तुम्हाला कुठे जायचे आहे?',
};

// Words that name the demo destination: a text request with one of them gets the demo plan.
const DESTINATIONS = ['college', 'coep', 'कॉलेज', 'कॉलेजला', 'स्वारगेट', 'swargate'];

let saved = preferences as unknown as Preferences;

function plan(body: OrchestratorInput): FinalResponse {
  const understood =
    body.input_type === 'form' ||
    DESTINATIONS.some((word) => (body.text ?? '').toLowerCase().includes(word));
  const language = body.language_hint ?? 'en';
  if (!understood) {
    return {
      ...(clarifyPlan as unknown as FinalResponse),
      request_id: body.request_id,
      language,
      clarification_question: CLARIFY[language],
      transcript: body.input_type === 'voice' ? 'मला जायचे आहे' : null,
    };
  }
  return { ...(demoPlan as unknown as FinalResponse), request_id: body.request_id };
}

function suggest(query: string): PlaceSuggestResponse {
  const q = query.trim().toLowerCase();
  const all = (places as PlaceSuggestResponse).items;
  if (q === 'college' || q === 'कॉलेज') {
    return { items: all.filter((p) => p.kind === 'college') };
  }
  return { items: all.filter((p) => p.name.toLowerCase().includes(q)) };
}

function route({ method, path, body, query }: TransportRequest): TransportResponse {
  const ok = (value: unknown): TransportResponse => ({ status: 200, body: value });
  const fail = (status: number, code: string, message: string): TransportResponse => ({
    status,
    body: { error: { code, message }, request_id: 'r_mock0000' },
  });

  switch (`${method} ${path}`) {
    case 'GET /v1/config':
      return ok(config as unknown as ConfigResponse);
    case 'POST /v1/auth/otp/request':
      return ok({ sent: true, expires_in_s: 300, demo: true });
    case 'POST /v1/auth/otp/verify':
      return (body as { otp?: string }).otp === MOCK_OTP
        ? ok(tokens as unknown as TokenResponse)
        : fail(401, 'unauthorized', 'Wrong code');
    case 'POST /v1/auth/refresh':
      return ok(tokens as unknown as TokenResponse);
    case 'GET /v1/me/preferences':
      return ok(saved);
    case 'PUT /v1/me/preferences': {
      const next = body as Preferences;
      saved = { ...next, saved_places: next.saved_places ?? saved.saved_places };
      return ok(saved);
    }
    case 'DELETE /v1/me':
      return ok({ deleted: true });
    case 'POST /v1/me/device-token':
      return ok({ registered: true });
    case 'GET /v1/places/suggest':
      return ok(suggest(String(query?.q ?? '')));
    case 'POST /v1/voice/upload':
      return ok(voice as unknown as VoiceUploadResponse);
    case 'POST /v1/plan':
      return ok(plan(body as OrchestratorInput));
    case 'POST /v1/book':
      return ok(booking as unknown as BookingResponse);
    case 'GET /v1/bookings':
      return ok(bookings as unknown as BookingsResponse);
    case 'GET /v1/alerts':
      return ok(alerts);
    case 'POST /v1/feedback':
      return ok({ feedback_saved: true });
    default:
      if (method === 'GET' && path.startsWith('/v1/bookings/')) return ok(booking);
      return fail(404, 'not_found', `No mock for ${method} ${path}`);
  }
}

export const mockTransport =
  (delayMs: number): Transport =>
  async (request) => {
    if (delayMs > 0) await new Promise((resolve) => setTimeout(resolve, delayMs));
    return route(request);
  };

export const handleMock: Transport = mockTransport(DELAY_MS);
