/* Generated from contracts/agents/parsed_request.json by `npm run types`. Do not edit. */

/**
 * Agent 2 output (Doc 2 §4). Weights always sum to 1.
 */
export interface ParsedRequest {
  request_id: string;
  language: 'en' | 'hi' | 'mr';
  origin?: Place | null;
  destination?: Place | null;
  depart_after: string;
  constraints?: Constraints;
  weights: Weights;
  needs_clarification?: boolean;
  clarification_question?: string | null;
  confidence: number;
}
export interface Place {
  name?: string | null;
  lat: number;
  lon: number;
}
/**
 * Hard limits. Never invented: only what the user stated or saved defaults (Backend Guide §9 Agent 2).
 */
export interface Constraints {
  max_cost_inr?: number | null;
  arrive_by?: string | null;
  max_walk_m?: number | null;
  min_p_on_time?: number | null;
  /**
   * @minItems 1
   */
  modes_allowed?: [
    'walk' | 'bus' | 'metro' | 'train' | 'auto' | 'cab',
    ...('walk' | 'bus' | 'metro' | 'train' | 'auto' | 'cab')[]
  ];
}
/**
 * Exactly six weights summing to 1. Within 1e-6 of 1 they are normalised; otherwise rejected.
 */
export interface Weights {
  time: number;
  cost: number;
  safety: number;
  crowd: number;
  walk: number;
  on_time: number;
}
