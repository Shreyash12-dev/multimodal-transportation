// "Find another route" (S13): a new form request from where the user is to where the booked trip ends.
import type { Constraints, Journey, Language, OrchestratorInput, PlaceValue } from '@/types';

import { endpointName } from './results';
import { newRequestId } from './time';

/** The end of the booked journey, or null when the response gave it no coordinates. */
export function tripDestination(journey: Journey, fallbackName: string): PlaceValue | null {
  const end = journey.legs[journey.legs.length - 1]?.to;
  if (!end || end.lat == null || end.lon == null) return null;
  return { name: endpointName(end, fallbackName), lat: end.lat, lon: end.lon };
}

/** Where to start when the phone's position is unknown: the start of the first leg not finished yet. */
export function tripPosition(journey: Journey, now: string, fallbackName: string): PlaceValue | null {
  const legs = journey.legs;
  const leg = legs.find((l) => Date.parse(l.arrive) > Date.parse(now)) ?? legs[legs.length - 1];
  const point = leg?.from;
  if (!point || point.lat == null || point.lon == null) return null;
  return { name: endpointName(point, fallbackName), lat: point.lat, lon: point.lon };
}

export interface RebookInput {
  from: PlaceValue;
  to: PlaceValue;
  now: string;
  language: Language;
  /** The request that was booked, when this phone still has it: its limits and priorities are repeated. */
  booked?: OrchestratorInput | null;
  /** The saved walking limit, used when the booked request is unknown. */
  maxWalkM: number;
  requestId?: string;
}

export function buildRebook(input: RebookInput): OrchestratorInput {
  const form = input.booked?.form;
  const constraints: Constraints = form ? { ...form.constraints } : { max_walk_m: input.maxWalkM };
  // A deadline that has passed cannot be met by any route, so it is not sent again.
  if (constraints.arrive_by && Date.parse(constraints.arrive_by) <= Date.parse(input.now)) {
    delete constraints.arrive_by;
    delete constraints.min_p_on_time;
  }
  const ui = input.booked?.ui_overrides;
  return {
    request_id: input.requestId ?? newRequestId(),
    input_type: 'form',
    language_hint: input.language,
    user_location: { lat: input.from.lat, lon: input.from.lon },
    now: input.now,
    ...(ui && Object.keys(ui).length > 0 ? { ui_overrides: ui } : {}),
    form: { origin: input.from, destination: input.to, depart_after: input.now, constraints },
  };
}
