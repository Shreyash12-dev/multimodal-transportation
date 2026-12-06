/* Generated from contracts/agents/final_response.json by `npm run types`. Do not edit. */

export interface FinalResponse {
  request_id: string;
  language: 'en' | 'hi' | 'mr';
  status: 'ok' | 'clarify' | 'error';
  recommendations?: Recommendation[];
  removed?: Removed[];
  next_bus_advice?: NextBusAdvice | null;
  what_if?: WhatIfItem[];
  explanation_text?: string;
  audio_url?: string | null;
  warnings?: string[];
  latency_ms: number;
  clarification_question?: string | null;
  latest_safe_departure?: string | null;
  transcript?: string | null;
}
export interface Recommendation {
  rank: number;
  score: number;
  journey: Journey;
  metrics: Metrics;
  reasons?: string[];
  model_versions?: {
    [k: string]: string;
  } | null;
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
export interface Metrics {
  time_min_p50: number;
  time_min_p90: number;
  p_on_time: number;
  total_cost_inr: number;
  cost_is_estimate: boolean;
  crowd_level: 'Low' | 'Medium' | 'High';
  crowd_score: number;
  seat_chance: number;
  safety_score: number;
  walk_m: number;
  accessibility?: Accessibility;
  safety_factors?: {
    [k: string]: number;
  } | null;
  fare_per_person_inr?: number | null;
  fare_per_vehicle_inr?: number | null;
}
export interface Removed {
  journey_id: string;
  reason: string;
  modes?: ('bus' | 'metro' | 'train' | 'auto' | 'cab')[] | null;
  route_short_names?: string[] | null;
}
export interface NextBusAdvice {
  decision: 'wait' | 'take_now';
  extra_wait_min: number;
  reason_code: string;
  buses: Bus[];
  p_on_time_if_wait?: number | null;
}
export interface Bus {
  trip_id: string;
  arrives_in_min: number;
  crowd_level: 'Low' | 'Medium' | 'High';
  seat_chance: number;
  route_short_name?: string | null;
  stop_name?: string | null;
  lat?: number | null;
  lon?: number | null;
}
export interface WhatIfItem {
  label: string;
  depart: string;
  time_min: number;
  cost_inr: number;
  crowd_level: 'Low' | 'Medium' | 'High';
  p_on_time?: number | null;
}
