import type { OtpRequest, OtpRequestResponse, OtpVerify, TokenResponse } from '@/types';

import { apiRequest } from './client';

export const requestOtp = (body: OtpRequest) =>
  apiRequest<OtpRequestResponse>('/v1/auth/otp/request', { method: 'POST', body, auth: false });

export const verifyOtp = (body: OtpVerify) =>
  apiRequest<TokenResponse>('/v1/auth/otp/verify', { method: 'POST', body, auth: false });

/** Log out: the server revokes this refresh token, so a copy of it stops working. */
export const revokeToken = (refreshToken: string) =>
  apiRequest<{ logged_out: boolean }>('/v1/auth/logout', {
    method: 'POST',
    body: { refresh_token: refreshToken },
    auth: false,
  });
