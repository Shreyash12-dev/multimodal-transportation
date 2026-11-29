/* Generated from contracts/agents/bookings_response.json by `npm run types`. Do not edit. */

export interface BookingsResponse {
  bookings: BookingResponse[];
}
export interface BookingResponse {
  booking_id: string;
  status: 'confirmed' | 'cancelled';
  is_demo: boolean;
  ticket: Ticket;
  total_cost_inr: number;
  journey_id?: string | null;
  request_id?: string | null;
  passengers?: number | null;
  created_at?: string | null;
  journey?: Journey | null;
  phase?: ('upcoming' | 'active' | 'past') | null;
  rated?: boolean | null;
}
export interface Ticket {
  qr_payload: string;
  valid_from: string;
  valid_to: string;
}
export interface Journey {
  journey_id: string;
  city: 'pune' | 'mumbai' | 'nashik';
  /**
   * @minItems 1
   */
  legs: [Leg, ...Leg[]];
  transfers: number;
  scheduled_total_min: number;
  first_mile?: MileSegment | null;
  last_mile?: MileSegment | null;
  variants?: string[] | null;
  variant_of?: string | null;
  polyline?: LatLon[] | null;
}
export interface Leg {
  leg_id: string;
  mode: 'walk' | 'bus' | 'metro' | 'train' | 'auto' | 'cab';
  route_id?: string | null;
  trip_id?: string | null;
  from: LegEndpoint;
  to: LegEndpoint;
  depart: string;
  arrive: string;
  distance_m: number;
  stop_sequence?: number | null;
  stops_total?: number | null;
  route_short_name?: string | null;
  intermediate_stops?: LegEndpoint[] | null;
  alternatives?: LegDeparture[] | null;
  polyline?: LatLon[] | null;
  accessibility?: Accessibility | null;
}
/**
 * A leg's from/to: a stop (stop_id) or a point (lat/lon).
 *
 * On stops, stop_name/lat/lon are the O3 display fields.
 */
export interface LegEndpoint {
  name?: string | null;
  stop_id?: string | null;
  lat?: number | null;
  lon?: number | null;
  stop_name?: string | null;
}
/**
 * (+) One departure of the same route from the same boarding stop (Agent 3 -> Agent 6 next-bus).
 */
export interface LegDeparture {
  trip_id: string;
  depart: string;
  arrive?: string | null;
}
export interface LatLon {
  lat: number;
  lon: number;
}
export interface Accessibility {
  step_free?: boolean | null;
  footpath_quality?: ('good' | 'fair' | 'poor') | null;
}
/**
 * first_mile / last_mile from the Last-mile agent (Doc 2 §5 Agent 4).
 */
export interface MileSegment {
  mode: 'walk' | 'auto' | 'cab';
  distance_m: number;
  duration_min: number;
  cost_inr: number;
  wait_p50_min?: number;
  wait_p90_min?: number | null;
  availability_prob?: number | null;
  accessibility?: Accessibility | null;
  is_estimate?: boolean | null;
}
