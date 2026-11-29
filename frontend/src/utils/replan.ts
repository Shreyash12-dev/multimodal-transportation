// A new POST /v1/plan from the results on screen: another language, other priorities, a refresh, a higher
// budget or another departure time. Field names as in contracts/agents/orchestrator_input.json.
import type {
  Constraints,
  FinalResponse,
  FormInput,
  Language,
  LegEndpoint,
  OrchestratorInput,
  Place,
  UiOverrides,
  Weights,
} from '@/types';

import { endpointName } from './results';
import { newRequestId } from './time';
import { normaliseWeights } from './weights';

export interface ReplanSource {
  /** The request that produced these results; null if it is no longer known. */
  request: OrchestratorInput | null;
  response: FinalResponse;
  /** Names for a start and destination that have none of their own, in the user's language. */
  startName: string;
  destinationName: string;
}

export interface ReplanChange {
  /** Device time (or the demo time) of the new request. */
  now: string;
  language?: Language;
  weights?: Weights;
  departAfter?: string;
  maxCostInr?: number;
  requestId?: string;
}

/**
 * True when a re-plan of these results would lose limits the user typed or spoke: the response does not carry
 * the parsed limits, so a form built from it cannot repeat them.
 */
export function dropsStatedLimits(request: OrchestratorInput | null): boolean {
  return request?.input_type !== 'form';
}

function point(end: LegEndpoint, fallback: string): Place | null {
  if (end.lat == null || end.lon == null) return null;
  return { name: endpointName(end, fallback), lat: end.lat, lon: end.lon };
}

/** The form of a request that had none: start and destination are the ends of the best journey. */
function formFromResults(source: ReplanSource, now: string): FormInput | null {
  const legs = source.response.recommendations?.[0]?.journey.legs;
  if (!legs) return null;
  const origin = point(legs[0].from, source.startName);
  const destination = point(legs[legs.length - 1]!.to, source.destinationName);
  if (!origin || !destination) return null;
  return { origin, destination, depart_after: now, constraints: {} };
}

/** "Leave now" stays now; a later departure the user chose stays until it has passed. */
function refreshedDeparture(request: OrchestratorInput, form: FormInput, now: string): string {
  const chosenLater = form.depart_after !== request.now && Date.parse(form.depart_after) > Date.parse(now);
  return chosenLater ? form.depart_after : now;
}

/**
 * A new request_id every time (the backend would replay a finished one). A chat or voice request is sent again
 * as text, so the limits stated in it are parsed again; a new departure time or budget can only be said with a
 * form. Returns null when there is nothing to build from.
 */
export function buildReplan(source: ReplanSource, change: ReplanChange): OrchestratorInput | null {
  const { request, response } = source;
  const needsForm = change.departAfter !== undefined || change.maxCostInr !== undefined;
  const said = request?.input_type === 'voice' ? response.transcript : request?.text;
  const resend = !needsForm && request !== null && request.input_type !== 'form';

  const ui: UiOverrides = { ...request?.ui_overrides };
  if (change.weights) ui.weights = normaliseWeights(change.weights);

  const base = {
    request_id: change.requestId ?? newRequestId(),
    language_hint: change.language ?? request?.language_hint ?? response.language,
    now: change.now,
    ...(Object.keys(ui).length > 0 ? { ui_overrides: ui } : {}),
  };

  if (resend) {
    const user_location = request.user_location;
    const where = user_location ? { user_location } : {};
    if (said) return { ...base, ...where, input_type: 'text', text: said };
    if (request.audio_url) return { ...base, ...where, input_type: 'voice', audio_url: request.audio_url };
  }

  const known = request?.form;
  const form = known ?? formFromResults(source, change.now);
  if (!form) return null;
  const constraints: Constraints = { ...form.constraints };
  if (change.maxCostInr !== undefined) constraints.max_cost_inr = change.maxCostInr;
  const depart_after =
    change.departAfter ?? (known && request ? refreshedDeparture(request, known, change.now) : change.now);
  return {
    ...base,
    input_type: 'form',
    user_location: request?.user_location ?? { lat: form.origin.lat, lon: form.origin.lon },
    form: { ...form, depart_after, constraints },
  };
}
