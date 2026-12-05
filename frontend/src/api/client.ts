// The one way to call the backend: base URL, Bearer token, silent refresh on 401, 429, 6-second timeout.
// Retrying is the caller's choice and resends the same body (same request_id), which the backend answers
// idempotently.
import { useSession } from '@/store/session';
import type { TokenResponse } from '@/types';
import { handleMock } from '@mocks/handlers';
import { handleWebDemo } from '@mocks/webDemo';

import { API_BASE_URL, USE_MOCKS, WEB_DEMO } from './config';
import { ApiError, errorFromResponse, isApiError } from './errors';
import { httpTransport, type Method, type Transport, type TransportRequest } from './transport';

export const TIMEOUT_MS = 6000;

export interface RequestOptions {
  method?: Method;
  query?: TransportRequest['query'];
  body?: unknown;
  form?: FormData;
  /** false for the calls made without a token (config, login). */
  auth?: boolean;
  timeoutMs?: number;
}

const mocked = WEB_DEMO ? handleWebDemo : handleMock;
let transport: Transport = USE_MOCKS ? mocked : httpTransport(API_BASE_URL);

/** Tests replace the transport. */
export function setTransport(next: Transport): void {
  transport = next;
}

let refreshing: Promise<void> | null = null;

/**
 * One refresh at a time. The refresh token rotates and the backend revokes every token of the user when a
 * used one is presented again, so parallel 401s must share a single call.
 */
function refreshTokens(): Promise<void> {
  refreshing ??= (async () => {
    const { session, setTokens, clear } = useSession.getState();
    if (!session) throw new ApiError('unauthorized', 'Not signed in', 401);
    const response = await transport({
      method: 'POST',
      path: '/v1/auth/refresh',
      headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
      body: { refresh_token: session.refreshToken },
      timeoutMs: TIMEOUT_MS,
    });
    if (response.status >= 200 && response.status < 300) {
      await setTokens(response.body as TokenResponse);
      return;
    }
    const error = errorFromResponse(response.status, response.body, response.retryAfter);
    // Refused: signed out, the app goes back to S03. A 5xx keeps the session for a later try.
    if (error.kind === 'unauthorized' || error.status === 422) await clear();
    throw error;
  })().finally(() => {
    refreshing = null;
  });
  return refreshing;
}

export async function apiRequest<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { method = 'GET', query, body, form, auth = true, timeoutMs = TIMEOUT_MS } = options;

  const send = async () => {
    const token = auth ? useSession.getState().session?.accessToken : undefined;
    const headers: Record<string, string> = { Accept: 'application/json' };
    if (body !== undefined) headers['Content-Type'] = 'application/json';
    if (token) headers.Authorization = `Bearer ${token}`;
    const response = await transport({ method, path, query, headers, body, form, timeoutMs });
    return { response, token };
  };

  let { response, token } = await send();
  if (response.status === 401 && auth) {
    // Another call may have refreshed while this one was on its way: then just send it again.
    const current = useSession.getState().session?.accessToken;
    if (current && current === token) await refreshTokens();
    else if (!current) throw new ApiError('unauthorized', 'Not signed in', 401);
    ({ response } = await send());
    if (response.status === 401) await useSession.getState().clear();
  }

  if (response.status >= 200 && response.status < 300) return response.body as T;
  throw errorFromResponse(response.status, response.body, response.retryAfter);
}

/** TanStack Query: retry what may pass on its own, never a refused request. */
export function shouldRetry(failureCount: number, error: unknown): boolean {
  if (isApiError(error) && !['unreachable', 'timeout', 'server'].includes(error.kind)) return false;
  return failureCount < 1;
}
