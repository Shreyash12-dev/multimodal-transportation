/* Generated from contracts/agents/orchestrator_input.json by `npm run types`. Do not edit. */

/**
 * POST /v1/plan body. user_id is always taken from the token; a body value is ignored.
 */
export interface OrchestratorInput {
  request_id: string;
  user_id?: string | null;
  input_type: 'text' | 'voice' | 'form';
  text?: string | null;
  audio_url?: string | null;
  language_hint?: ('en' | 'hi' | 'mr') | null;
  user_location?: LatLon | null;
  now: string;
  ui_overrides?: UiOverrides;
  form?: FormInput | null;
}
export interface LatLon {
  lat: number;
  lon: number;
}
export interface UiOverrides {
  weights?: Weights | null;
  night_mode?: boolean | null;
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
/**
 * O1: form / slider path. The LLM parse is skipped and the ParsedRequest is built in code.
 */
export interface FormInput {
  origin: Place;
  destination: Place;
  depart_after: string;
  constraints?: Constraints;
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
