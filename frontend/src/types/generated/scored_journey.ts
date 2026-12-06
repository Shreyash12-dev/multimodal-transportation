/* Generated from contracts/agents/scored_journey.json by `npm run types`. Do not edit. */

export interface ScoredJourney {
  journey_id: string;
  metrics: Metrics;
  model_versions: {
    [k: string]: string;
  };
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
export interface Accessibility {
  step_free?: boolean | null;
  footpath_quality?: ('good' | 'fair' | 'poor') | null;
}
