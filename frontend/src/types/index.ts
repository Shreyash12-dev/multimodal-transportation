// App-facing type names. Everything under ./generated comes from contracts/agents (`npm run types`);
// the types written by hand here are the auth request bodies, which have no contract file.
import type { ConfigResponse } from './generated/config';
import type { FinalResponse as FinalResponseT } from './generated/final_response';
import type { OrchestratorInput as OrchestratorInputT } from './generated/orchestrator_input';

export type * from './generated';
export type { Weights, Place, LatLon, Constraints, FormInput, UiOverrides } from './generated/orchestrator_input';
export type {
  Recommendation,
  Removed,
  Leg,
  Metrics,
  NextBusAdvice,
  WhatIfItem,
  Bus,
  LegEndpoint,
  MileSegment,
} from './generated/final_response';
export type { CityInfo } from './generated/config';
export type { PlaceSuggestion } from './generated/place_suggestions';
export type { Alert } from './generated/alerts';
export type { CrowdFeedback, RatingRequest } from './generated/feedback_request';
export type { SavedPlaceIn } from './generated/preferences';

export type Language = FinalResponseT['language'];
export type InputType = OrchestratorInputT['input_type'];
export type City = ConfigResponse['cities'][number]['city'];
export type CrowdLevel = 'Low' | 'Medium' | 'High';
export type NightMode = 'auto' | 'on' | 'off';

/** A chosen point, as returned by the place picker (S06). */
export interface PlaceValue {
  name: string;
  lat: number;
  lon: number;
}

/** POST /v1/auth/otp/request, /verify, /refresh bodies (app/schemas/response.py, no contract file). */
export interface OtpRequest {
  phone: string;
}
export interface OtpRequestResponse {
  sent: boolean;
  expires_in_s: number;
  demo: boolean;
}
export interface OtpVerify {
  phone: string;
  otp: string;
  language?: Language;
}
export interface RefreshRequest {
  refresh_token: string;
}
