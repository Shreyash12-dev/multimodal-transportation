import NetInfo from '@react-native-community/netinfo';

import { apiRequest, setTransport, shouldRetry } from '@/api/client';
import { mediaUrl, resolveBaseUrl } from '@/api/config';
import { ApiError } from '@/api/errors';
import { sendPlan } from '@/api/plan';
import { buildUrl, httpTransport, type TransportRequest, type TransportResponse } from '@/api/transport';
import { useSession } from '@/store/session';
import type { BookingResponse, OrchestratorInput } from '@/types';
import { unratedTrip } from '@/utils/trip';

const session = { accessToken: 'old-access', refreshToken: 'refresh-1', userId: 'u_1', demo: true };
const newTokens = {
  access_token: 'new-access',
  refresh_token: 'refresh-2',
  token_type: 'bearer',
  expires_in_s: 900,
  user_id: 'u_1',
  demo: true,
};
const unauthorized: TransportResponse = {
  status: 401,
  body: { error: { code: 'unauthorized', message: 'Token expired' } },
};

/** A backend that accepts only `valid` access tokens and rotates the refresh token once. */
function backend(valid = 'new-access') {
  const calls: TransportRequest[] = [];
  setTransport(async (request) => {
    calls.push(request);
    if (request.path === '/v1/auth/refresh') {
      const sent = (request.body as { refresh_token: string }).refresh_token;
      return sent === 'refresh-1' ? { status: 200, body: newTokens } : unauthorized;
    }
    return request.headers.Authorization === `Bearer ${valid}`
      ? { status: 200, body: { path: request.path } }
      : unauthorized;
  });
  return calls;
}

beforeEach(() => useSession.setState({ hydrated: true, session }));

describe('Bearer token and silent refresh', () => {
  it('sends the access token, and none for calls without login', async () => {
    const calls = backend('old-access');
    await apiRequest('/v1/me/preferences');
    await apiRequest('/v1/config', { auth: false }).catch(() => undefined);
    expect(calls[0]!.headers.Authorization).toBe('Bearer old-access');
    expect(calls[1]!.headers).not.toHaveProperty('Authorization');
    expect(calls[0]!.timeoutMs).toBe(6000);
  });

  it('refreshes on 401, saves the rotated token and repeats the call', async () => {
    const calls = backend();
    await expect(apiRequest('/v1/me/preferences')).resolves.toEqual({ path: '/v1/me/preferences' });
    expect(calls.map((c) => c.path)).toEqual(['/v1/me/preferences', '/v1/auth/refresh', '/v1/me/preferences']);
    expect(useSession.getState().session).toMatchObject({
      accessToken: 'new-access',
      refreshToken: 'refresh-2',
    });
  });

  it('refreshes only once for parallel 401s (a reused refresh token would end the session)', async () => {
    const calls = backend();
    await Promise.all([apiRequest('/a'), apiRequest('/b'), apiRequest('/c')]);
    expect(calls.filter((c) => c.path === '/v1/auth/refresh')).toHaveLength(1);
    expect(useSession.getState().session?.refreshToken).toBe('refresh-2');
  });

  it('signs out when the refresh is refused, so the app returns to login', async () => {
    useSession.setState({ session: { ...session, refreshToken: 'revoked' } });
    backend();
    await expect(apiRequest('/v1/me/preferences')).rejects.toMatchObject({ kind: 'unauthorized' });
    expect(useSession.getState().session).toBeNull();
  });

  it('keeps the session when the refresh fails because of the server', async () => {
    setTransport(async (r) => (r.path === '/v1/auth/refresh' ? { status: 503, body: null } : unauthorized));
    await expect(apiRequest('/x')).rejects.toMatchObject({ kind: 'server' });
    expect(useSession.getState().session).not.toBeNull();
  });

  it('signs out when the fresh token is refused too (account deleted)', async () => {
    backend('never');
    await expect(apiRequest('/x')).rejects.toMatchObject({ kind: 'unauthorized' });
    expect(useSession.getState().session).toBeNull();
  });

  it('does not refresh for a login call', async () => {
    const calls = backend();
    await expect(
      apiRequest('/v1/auth/otp/verify', { method: 'POST', body: {}, auth: false }),
    ).rejects.toMatchObject({ kind: 'unauthorized' });
    expect(calls).toHaveLength(1);
    expect(useSession.getState().session).not.toBeNull();
  });
});

describe('errors', () => {
  const answer = (response: TransportResponse) => setTransport(async () => response);

  it('turns 429 into "please wait" with Retry-After', async () => {
    answer({ status: 429, body: { error: { code: 'rate_limited', message: 'slow' } }, retryAfter: '12' });
    await expect(apiRequest('/v1/plan')).rejects.toMatchObject({ kind: 'rate_limited', retryAfterS: 12 });
  });

  it('classifies 5xx, outside area and other refusals', async () => {
    answer({ status: 502, body: 'bad gateway' });
    await expect(apiRequest('/a')).rejects.toMatchObject({ kind: 'server' });
    answer({ status: 400, body: { error: { code: 'outside_service_area', message: 'x' } } });
    await expect(apiRequest('/a')).rejects.toMatchObject({ kind: 'outside_area' });
    answer({ status: 400, body: { error: { code: 'clock_skew', message: 'x' } } });
    await expect(apiRequest('/a')).rejects.toMatchObject({ kind: 'client', code: 'clock_skew' });
  });

  it('retries a plan with the same request_id', async () => {
    const bodies: OrchestratorInput[] = [];
    setTransport(async (r) => {
      bodies.push(r.body as OrchestratorInput);
      if (bodies.length === 1) throw new ApiError('timeout', 'slow');
      return { status: 200, body: { request_id: 'r_same0001', status: 'ok' } };
    });
    const request: OrchestratorInput = {
      request_id: 'r_same0001',
      input_type: 'text',
      text: 'x',
      now: '2026-11-12T07:40:00+05:30',
    };
    await expect(sendPlan(request)).rejects.toMatchObject({ kind: 'timeout' });
    await sendPlan(request);
    expect(bodies.map((b) => b.request_id)).toEqual(['r_same0001', 'r_same0001']);
  });

  it('lets queries retry only what can pass on its own', () => {
    expect(shouldRetry(0, new ApiError('timeout', 'x'))).toBe(true);
    expect(shouldRetry(1, new ApiError('timeout', 'x'))).toBe(false);
    expect(shouldRetry(0, new ApiError('rate_limited', 'x'))).toBe(false);
    expect(shouldRetry(0, new ApiError('unauthorized', 'x'))).toBe(false);
  });
});

describe('httpTransport', () => {
  const request: TransportRequest = { method: 'GET', path: '/v1/config', headers: {}, timeoutMs: 20 };
  const realFetch = global.fetch;
  afterEach(() => {
    global.fetch = realFetch;
    jest.restoreAllMocks();
  });

  it('gives up after the timeout', async () => {
    global.fetch = jest.fn(
      (_url, init) =>
        new Promise((_resolve, reject) => {
          (init as RequestInit).signal!.addEventListener('abort', () => reject(new Error('aborted')));
        }),
    ) as unknown as typeof fetch;
    await expect(httpTransport('http://pc:8001')(request)).rejects.toMatchObject({ kind: 'timeout' });
  });

  it('tells no internet from an unreachable server', async () => {
    global.fetch = jest.fn(async () => {
      throw new TypeError('Network request failed');
    }) as unknown as typeof fetch;
    const net = jest.spyOn(NetInfo, 'fetch');
    net.mockResolvedValueOnce({ isConnected: false } as never);
    await expect(httpTransport('http://pc:8001')(request)).rejects.toMatchObject({ kind: 'offline' });
    net.mockResolvedValueOnce({ isConnected: true } as never);
    await expect(httpTransport('http://pc:8001')(request)).rejects.toMatchObject({ kind: 'unreachable' });
  });

  it('reads JSON and Retry-After, and survives a non-JSON body', async () => {
    global.fetch = jest.fn(async () => ({
      status: 429,
      text: async () => '<html>',
      headers: { get: () => '5' },
    })) as unknown as typeof fetch;
    await expect(httpTransport('http://pc:8001')(request)).resolves.toEqual({
      status: 429,
      body: null,
      retryAfter: '5',
    });
  });

  it('builds query strings, leaving empty values out', () => {
    expect(buildUrl('http://h', '/v1/places/suggest', { q: 'कॉलेज', lat: undefined, limit: 5 })).toBe(
      `http://h/v1/places/suggest?q=${encodeURIComponent('कॉलेज')}&limit=5`,
    );
  });
});

describe('API base URL', () => {
  it('follows the Expo dev server host on a phone', () => {
    expect(resolveBaseUrl({ platform: 'android', hostUri: '192.168.43.15:8082' })).toBe(
      'http://192.168.43.15:8001',
    );
    expect(resolveBaseUrl({ platform: 'ios', hostUri: 'exp://10.0.0.7:8082/--/' })).toBe('http://10.0.0.7:8001');
    expect(resolveBaseUrl({ platform: 'android', hostUri: '[fe80::1]:8082' })).toBe('http://[fe80::1]:8001');
  });
  it('is localhost on web and without a host', () => {
    expect(resolveBaseUrl({ platform: 'web', hostUri: '192.168.43.15:8082' })).toBe('http://localhost:8001');
    expect(resolveBaseUrl({ platform: 'android' })).toBe('http://localhost:8001');
  });
  it('lets API_BASE_URL override everything', () => {
    expect(
      resolveBaseUrl({ override: ' https://api.example.org/ ', platform: 'web', hostUri: '1.2.3.4:8082' }),
    ).toBe('https://api.example.org');
  });
  it('points signed media links at the API host', () => {
    expect(mediaUrl('http://localhost:8001/media/abc.def', 'http://192.168.1.2:8001')).toBe(
      'http://192.168.1.2:8001/media/abc.def',
    );
    expect(mediaUrl('https://cdn.example.org/x.wav', 'http://a:1')).toBe('https://cdn.example.org/x.wav');
  });
});

describe('Rate your last ride', () => {
  const trip = (id: string, phase: 'past' | 'upcoming', rated: boolean, validTo: string) =>
    ({
      booking_id: id,
      status: 'confirmed',
      phase,
      rated,
      ticket: { qr_payload: `TKT|${id}|j_001`, valid_from: validTo, valid_to: validTo },
    }) as BookingResponse;

  it('picks the newest finished trip without a rating', () => {
    const list = [
      trip('b_1', 'past', false, '2026-11-10T10:00:00+05:30'),
      trip('b_2', 'past', true, '2026-11-11T10:00:00+05:30'),
      trip('b_3', 'upcoming', false, '2026-11-13T10:00:00+05:30'),
      trip('b_4', 'past', false, '2026-11-11T08:00:00+05:30'),
    ];
    const now = '2026-11-12T12:00:00+05:30';
    expect(unratedTrip(list, {}, now)?.booking_id).toBe('b_4');
    // something already sent from this phone: nothing left to ask about that ride
    expect(unratedTrip(list, { b_4: { legs: {}, stars: 5 } }, now)?.booking_id).toBe('b_1');
    expect(unratedTrip([], {}, now)).toBeNull();
  });
});
