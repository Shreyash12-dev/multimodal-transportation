// Reading a plan response for display. Nothing here ranks, filters or scores: it only looks things up in what
// the backend sent.
import type { FinalResponse, Journey, Leg, LegEndpoint, Recommendation, Removed } from '@/types';

export function findRecommendation(response: FinalResponse | null, journeyId: string): Recommendation | null {
  return response?.recommendations?.find((r) => r.journey.journey_id === journeyId) ?? null;
}

/** The reason a journey is in `removed`, else null. */
export function removedReason(response: FinalResponse, journeyId: string): string | null {
  return response.removed?.find((item) => item.journey_id === journeyId)?.reason ?? null;
}

const TRANSIT = new Set(['bus', 'metro', 'train']);

/**
 * What a removed option was, from its optional modes and route_short_names (Known issue 61): "Bus 125",
 * "Metro + Auto". Null when the backend did not say (an older response).
 */
export function removedLabel(item: Removed, modeName: (mode: string) => string): string | null {
  const modes = item.modes ?? [];
  if (!modes.length) return null;
  const names = [...(item.route_short_names ?? [])];
  const transit = modes.filter((m) => TRANSIT.has(m)).length;
  const paired = names.length === transit;
  const parts = modes.map((m) => {
    const name = paired && TRANSIT.has(m) ? names.shift() : undefined;
    return name ? `${modeName(m)} ${name}` : modeName(m);
  });
  const label = parts.join(' + ');
  return !paired && names.length ? `${label} (${names.join(', ')})` : label;
}

/**
 * No route passed the user's limits. The backend then answers status ok with the closest options as
 * recommendations, and each of them also stays in `removed` (Backend Guide §9 Agent 7).
 */
export function isNoRoute(response: FinalResponse): boolean {
  return (response.recommendations ?? []).every(
    (r) => removedReason(response, r.journey.journey_id) !== null,
  );
}

export type MileEnd = 'first' | 'last';

export interface VariantPair {
  walk: Recommendation;
  auto: Recommendation;
  /** Which ends differ between the two. */
  ends: MileEnd[];
}

const mileOf = (journey: Journey, end: MileEnd) => (end === 'first' ? journey.first_mile : journey.last_mile);

/**
 * The walk and auto versions of a journey, only when the response recommends both. The backend links them with
 * `variant_of` on the auto copy.
 */
export function variantPair(response: FinalResponse, chosen: Recommendation): VariantPair | null {
  const id = chosen.journey.journey_id;
  const other = response.recommendations?.find(
    ({ journey }) =>
      journey.journey_id !== id &&
      (journey.variant_of === id || chosen.journey.variant_of === journey.journey_id),
  );
  if (!other) return null;
  for (const [walk, auto] of [
    [chosen, other],
    [other, chosen],
  ] as const) {
    const ends = (['first', 'last'] as const).filter(
      (end) => mileOf(walk.journey, end)?.mode === 'walk' && mileOf(auto.journey, end)?.mode === 'auto',
    );
    if (ends.length > 0) return { walk, auto, ends };
  }
  return null;
}

// What the route engine calls a start or end that is only a point.
const PLACEHOLDERS = ['Origin', 'Destination'];

/** A stop's name, else the place's name, else the fallback (the user's own start or destination). */
export function endpointName(end: LegEndpoint, fallback: string): string {
  if (end.stop_name) return end.stop_name;
  return end.name && !PLACEHOLDERS.includes(end.name) ? end.name : fallback;
}

/** What to call the start and end of a journey: the places it names, else the user's own words for them. */
export function journeyNames(
  journey: Journey,
  startName: string,
  destinationName: string,
): { startName: string; destinationName: string } {
  const legs = journey.legs;
  return {
    startName: endpointName(legs[0].from, startName),
    destinationName: endpointName(legs[legs.length - 1]!.to, destinationName),
  };
}

/** Auto and cab run on the road: without live traffic their times are estimates (Frontend Guide §8). */
export function legTimeIsEstimate(leg: Leg, warnings: readonly string[]): boolean {
  return (leg.mode === 'auto' || leg.mode === 'cab') && warnings.includes('traffic_unavailable');
}

/** Frontend Guide §6 and §8: the door-to-door time is an estimate under either warning. */
export function timeIsEstimate(journey: Journey, warnings: readonly string[]): boolean {
  return (
    warnings.includes('delay_is_estimate') || journey.legs.some((leg) => legTimeIsEstimate(leg, warnings))
  );
}
