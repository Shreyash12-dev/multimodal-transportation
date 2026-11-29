/* Generated from contracts/agents/place_suggestions.json by `npm run types`. Do not edit. */

/**
 * GET /v1/places/suggest.
 */
export interface PlaceSuggestResponse {
  items: PlaceSuggestion[];
}
export interface PlaceSuggestion {
  name: string;
  lat: number;
  lon: number;
  kind: string;
  city?: ('pune' | 'mumbai' | 'nashik') | null;
}
