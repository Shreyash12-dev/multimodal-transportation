// Mock backend (Frontend Guide golden rule 1): answers every endpoint from the backend's own fixtures.
// Switched on with USE_MOCKS=true (`npm run mock`). Login: any phone number, OTP 123456.
import type { Transport, TransportRequest, TransportResponse } from '@/api/transport';
import type {
  BookingRequest,
  BookingResponse,
  ConfigResponse,
  FeedbackRequest,
  FinalResponse,
  OrchestratorInput,
  PlaceSuggestResponse,
  Preferences,
  Recommendation,
  TokenResponse,
  VoiceUploadResponse,
} from '@/types';

import alerts from './fixtures/alerts.json';
import tokens from './fixtures/auth_tokens.json';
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

const DEMO_PLAN = demoPlan as unknown as FinalResponse;

const offered = (journeyId: string) =>
  DEMO_PLAN.recommendations?.find((r) => r.journey.journey_id === journeyId);

/** The fixture booking as a ride already taken and not yet rated, with its journey. */
function pastRide(): BookingResponse {
  const [ride] = bookings.bookings as unknown as BookingResponse[];
  return {
    ...ride!,
    // from an earlier plan: booking the demo plan's route makes a new ticket
    request_id: 'r_past0001',
    journey: offered(ride!.journey_id ?? '')?.journey ?? null,
    phase: 'past',
    rated: false,
  };
}

let booked: BookingResponse[] = [pastRide()];
/** Bookings whose alert was already handed out: the backend returns each one once. */
const alerted = new Set<string>();

/** A fresh mock account (tests, and Delete my data). */
export function resetMock(): void {
  saved = preferences as unknown as Preferences;
  booked = [pastRide()];
  alerted.clear();
}

const minutesAfter = (iso: string, minutes: number): string => {
  // The same +05:30 text, moved by whole minutes.
  const ist = new Date(Date.parse(iso) + (330 + minutes) * 60_000).toISOString();
  return `${ist.slice(0, 19)}+05:30`;
};

/** The demo ticket of one offered route, as the booking agent makes it. `nowMs` decides its phase. */
export function ticketFor(
  body: BookingRequest,
  { journey, metrics }: Recommendation,
  id: string,
  nowMs: number,
): BookingResponse {
  const passengers = body.passengers ?? 1;
  const valid_from = minutesAfter(journey.legs[0].depart, -10);
  const valid_to = minutesAfter(journey.legs[journey.legs.length - 1]!.arrive, 60);
  return {
    booking_id: id,
    status: 'confirmed',
    is_demo: true,
    ticket: { qr_payload: `TKT|${id}|${body.journey_id}`, valid_from, valid_to },
    total_cost_inr: metrics.total_cost_inr * passengers,
    journey_id: body.journey_id,
    request_id: body.request_id,
    passengers,
    journey,
    phase: nowMs > Date.parse(valid_to) ? 'past' : nowMs < Date.parse(valid_from) ? 'upcoming' : 'active',
    rated: false,
  };
}

function makeBooking(body: BookingRequest): BookingResponse | null {
  const option = offered(body.journey_id);
  if (!option) return null;
  const again = booked.find((b) => b.request_id === body.request_id && b.journey_id === body.journey_id);
  if (again) return again;
  const made = ticketFor(body, option, `b_mock${String(booked.length).padStart(4, '0')}`, Date.now());
  booked = [made, ...booked];
  return made;
}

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

/** The demo's start, which the backend's place fixture does not hold (e2e/demo_request.yaml picks it). */
const DEMO_START: PlaceSuggestResponse['items'][number] = {
  name: 'Hinjewadi Phase 1',
  lat: 18.5913,
  lon: 73.7389,
  kind: 'landmark',
  city: 'pune',
};

function suggest(query: string): PlaceSuggestResponse {
  const q = query.trim().toLowerCase();
  const all = [...(places as PlaceSuggestResponse).items, DEMO_START];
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
    case 'POST /v1/auth/logout':
      return ok({ logged_out: true });
    case 'GET /v1/me/preferences':
      return ok(saved);
    case 'PUT /v1/me/preferences': {
      const next = body as Preferences;
      saved = { ...next, saved_places: next.saved_places ?? saved.saved_places };
      return ok(saved);
    }
    case 'DELETE /v1/me':
      resetMock();
      return ok({ deleted: true });
    case 'POST /v1/me/device-token':
      return ok({ registered: true });
    case 'GET /v1/places/suggest':
      return ok(suggest(String(query?.q ?? '')));
    case 'POST /v1/voice/upload':
      return ok(voice as unknown as VoiceUploadResponse);
    case 'POST /v1/plan':
      return ok(plan(body as OrchestratorInput));
    case 'POST /v1/book': {
      const made = makeBooking(body as BookingRequest);
      return made ? ok(made) : fail(404, 'not_found', 'This plan has expired. Please plan the trip again.');
    }
    case 'GET /v1/bookings':
      return ok({ bookings: booked });
    case 'GET /v1/alerts': {
      const id = String(query?.booking_id ?? '');
      if (!booked.some((b) => b.booking_id === id)) return fail(404, 'not_found', 'Booking not found');
      // unread until the app acknowledges them (POST /v1/alerts/{id}/read)
      const fresh = alerts.alerts
        .map((a) => ({ ...a, id: `${a.id}_${id}`, booking_id: id }))
        .filter((a) => !alerted.has(a.id));
      return ok({ alerts: fresh });
    }
    case 'POST /v1/feedback': {
      const rated = (body as FeedbackRequest).rating?.booking_id;
      booked = booked.map((b) => (b.booking_id === rated ? { ...b, rated: true } : b));
      return ok({ feedback_saved: true });
    }
    default: {
      if (method === 'GET' && path.startsWith('/v1/bookings/')) {
        const found = booked.find((b) => b.booking_id === path.slice('/v1/bookings/'.length));
        return found ? ok(found) : fail(404, 'not_found', 'Booking not found');
      }
      const read = /^\/v1\/alerts\/([^/]+)\/read$/.exec(path);
      if (method === 'POST' && read) {
        alerted.add(decodeURIComponent(read[1]!));
        return ok({ id: decodeURIComponent(read[1]!), read: true });
      }
      return fail(404, 'not_found', `No mock for ${method} ${path}`);
    }
  }
}

export const mockTransport =
  (delayMs: number): Transport =>
  async (request) => {
    if (delayMs > 0) await new Promise((resolve) => setTimeout(resolve, delayMs));
    return route(request);
  };

export const handleMock: Transport = mockTransport(DELAY_MS);
