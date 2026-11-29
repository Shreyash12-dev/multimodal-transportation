/* Generated from contracts/agents/booking_request.json by `npm run types`. Do not edit. */

/**
 * POST /v1/book. request_id is required (O2); user_id comes from the token.
 */
export interface BookingRequest {
  journey_id: string;
  request_id: string;
  passengers?: number;
  payment_mode?: 'demo';
  user_id?: string | null;
}
