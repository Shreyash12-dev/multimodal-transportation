// How a request leaves the app: real HTTP, or the mock handlers (USE_MOCKS=true).
import NetInfo from '@react-native-community/netinfo';

import { ApiError } from './errors';

export type Method = 'GET' | 'POST' | 'PUT' | 'DELETE';

export interface TransportRequest {
  method: Method;
  /** "/v1/plan" */
  path: string;
  query?: Record<string, string | number | undefined>;
  headers: Record<string, string>;
  /** JSON body. */
  body?: unknown;
  /** Multipart body (voice upload). */
  form?: FormData;
  timeoutMs: number;
}

export interface TransportResponse {
  status: number;
  body: unknown;
  retryAfter?: string | null;
}

export type Transport = (request: TransportRequest) => Promise<TransportResponse>;

export function buildUrl(base: string, path: string, query?: TransportRequest['query']): string {
  const params = Object.entries(query ?? {})
    .filter(([, value]) => value !== undefined && value !== '')
    .map(([key, value]) => `${encodeURIComponent(key)}=${encodeURIComponent(String(value))}`);
  return `${base}${path}${params.length ? `?${params.join('&')}` : ''}`;
}

export function httpTransport(baseUrl: string): Transport {
  return async (request) => {
    const controller = new AbortController();
    let timedOut = false;
    const timer = setTimeout(() => {
      timedOut = true;
      controller.abort();
    }, request.timeoutMs);
    try {
      const response = await fetch(buildUrl(baseUrl, request.path, request.query), {
        method: request.method,
        headers: request.headers,
        body: request.form ?? (request.body === undefined ? undefined : JSON.stringify(request.body)),
        signal: controller.signal,
      });
      const text = await response.text();
      let body: unknown = null;
      try {
        body = text ? JSON.parse(text) : null;
      } catch {
        body = null; // a proxy's HTML error page, for example
      }
      return { status: response.status, body, retryAfter: response.headers.get('Retry-After') };
    } catch (error) {
      if (timedOut) throw new ApiError('timeout', `No answer in ${request.timeoutMs} ms`);
      // Only isConnected is trusted: a hotspot without internet still reaches the PC.
      const net = await NetInfo.fetch().catch(() => null);
      if (net?.isConnected === false) throw new ApiError('offline', 'No internet connection');
      throw new ApiError('unreachable', error instanceof Error ? error.message : 'Network request failed');
    } finally {
      clearTimeout(timer);
    }
  };
}
