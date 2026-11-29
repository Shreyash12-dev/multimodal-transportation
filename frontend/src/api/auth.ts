import type { OtpRequest, OtpRequestResponse, OtpVerify, TokenResponse } from '@/types';

import { apiRequest } from './client';

export const requestOtp = (body: OtpRequest) =>
  apiRequest<OtpRequestResponse>('/v1/auth/otp/request', { method: 'POST', body, auth: false });

export const verifyOtp = (body: OtpVerify) =>
  apiRequest<TokenResponse>('/v1/auth/otp/verify', { method: 'POST', body, auth: false });
