/* Generated from contracts/agents/config.json by `npm run types`. Do not edit. */

/**
 * GET /v1/config.
 */
export interface ConfigResponse {
  show_p_on_time: boolean;
  voice_enabled: boolean;
  demo_mode: boolean;
  min_p_on_time: number;
  default_weights: Weights;
  night_weights?: Weights | null;
  slider_presets?: {
    [k: string]: Weights;
  } | null;
  cities: CityInfo[];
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
export interface CityInfo {
  city: 'pune' | 'mumbai' | 'nashik';
  name: string;
  center: LatLon;
  bbox: BBox;
}
export interface LatLon {
  lat: number;
  lon: number;
}
export interface BBox {
  min_lat: number;
  min_lon: number;
  max_lat: number;
  max_lon: number;
}
