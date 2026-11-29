/* Generated from contracts/agents/preferences.json by `npm run types`. Do not edit. */

/**
 * GET/PUT /v1/me/preferences.
 *
 * saved_places (optional): on PUT, omitted = unchanged; an object replaces the home/college/work set
 * (a label that is missing or null is removed). GET always returns the current set.
 */
export interface Preferences {
  weights: Weights;
  max_walk_m?: number;
  language?: 'en' | 'hi' | 'mr';
  night_mode?: 'auto' | 'on' | 'off';
  voice_replies?: boolean;
  saved_places?: {
    [k: string]: SavedPlaceIn | null;
  } | null;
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
 * A saved place. city is filled by the backend from the bounding boxes (points outside are rejected).
 */
export interface SavedPlaceIn {
  name: string;
  lat: number;
  lon: number;
  city?: ('pune' | 'mumbai' | 'nashik') | null;
}
