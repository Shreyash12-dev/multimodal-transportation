// Every failed call becomes an ApiError whose kind tells the screens what to show (Frontend Guide §8).

export type ApiErrorKind =
  | 'offline' // no internet
  | 'unreachable' // internet may be fine, the server does not answer the connection
  | 'timeout' // no answer in time
  | 'unauthorized'
  | 'rate_limited'
  | 'outside_area'
  | 'server' // HTTP 5xx
  | 'client'; // any other 4xx

export class ApiError extends Error {
  constructor(
    readonly kind: ApiErrorKind,
    message: string,
    readonly status?: number,
    readonly code?: string,
    readonly retryAfterS?: number,
  ) {
    super(message);
    this.name = 'ApiError';
  }
}

export function isApiError(error: unknown): error is ApiError {
  return error instanceof ApiError;
}

/** The backend's error body: {error: {code, message}, request_id}. */
export function errorFromResponse(status: number, body: unknown, retryAfter?: string | null): ApiError {
  const detail = (body as { error?: { code?: string; message?: string } } | null)?.error;
  const code = detail?.code;
  const message = detail?.message ?? `HTTP ${status}`;
  if (status === 401) return new ApiError('unauthorized', message, status, code);
  if (status === 429) {
    const wait = Number(retryAfter);
    return new ApiError('rate_limited', message, status, code, wait > 0 ? wait : undefined);
  }
  if (code === 'outside_service_area') return new ApiError('outside_area', message, status, code);
  if (status >= 500) return new ApiError('server', message, status, code);
  return new ApiError('client', message, status, code);
}
