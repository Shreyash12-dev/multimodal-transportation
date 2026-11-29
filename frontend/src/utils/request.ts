// Builds the POST /v1/plan body exactly as Frontend Guide §7. No user_id: the backend reads it from the token.
import type {
  Constraints,
  InputType,
  Language,
  LatLon,
  OrchestratorInput,
  PlaceValue,
  UiOverrides,
  Weights,
} from '@/types';

import { atClock, newRequestId } from './time';
import { normaliseWeights } from './weights';

/** What the constraint chips hold. Absent = the user set nothing; limits are never invented. */
export interface ChipValues {
  maxCostInr?: number | null;
  arriveBy?: string | null; // "HH:MM"
  departAt?: string | null; // "HH:MM"
  maxWalkM?: number | null;
}

export interface PlanDraft {
  inputType: InputType;
  language: Language;
  now: string;
  /** The origin chip: a chosen place, else the phone's location (or the fallback point). */
  userLocation: LatLon;
  text?: string;
  audioUrl?: string;
  /** Slider weights, only when the user moved the sliders for this plan. */
  sliderWeights?: Weights | null;
  /** Night toggle, only when the user touched it. */
  nightOverride?: boolean | null;
  origin?: PlaceValue;
  destination?: PlaceValue;
  chips?: ChipValues;
  /** A clarification answer or a retry reuses the id. */
  requestId?: string;
}

export function buildConstraints(chips: ChipValues, departAfter: string): Constraints {
  const out: Constraints = {};
  if (chips.maxCostInr != null) out.max_cost_inr = chips.maxCostInr;
  if (chips.arriveBy) out.arrive_by = atClock(departAfter, chips.arriveBy, true);
  if (chips.maxWalkM != null) out.max_walk_m = chips.maxWalkM;
  return out;
}

export function buildPlanRequest(draft: PlanDraft): OrchestratorInput {
  const body: OrchestratorInput = {
    request_id: draft.requestId ?? newRequestId(),
    input_type: draft.inputType,
    language_hint: draft.language,
    user_location: { lat: draft.userLocation.lat, lon: draft.userLocation.lon },
    now: draft.now,
  };

  const ui: UiOverrides = {};
  if (draft.sliderWeights) ui.weights = normaliseWeights(draft.sliderWeights);
  if (draft.nightOverride != null) ui.night_mode = draft.nightOverride;
  if (Object.keys(ui).length > 0) body.ui_overrides = ui;

  if (draft.inputType === 'text') {
    const text = draft.text?.trim();
    if (!text) throw new Error('A text request needs text');
    body.text = text;
  } else if (draft.inputType === 'voice') {
    if (!draft.audioUrl) throw new Error('A voice request needs audio_url');
    body.audio_url = draft.audioUrl;
  } else {
    if (!draft.origin || !draft.destination) throw new Error('A form request needs origin and destination');
    const chips = draft.chips ?? {};
    // A departure time earlier than now means that time tomorrow; none means now.
    const departAfter = chips.departAt ? atClock(draft.now, chips.departAt, true) : draft.now;
    body.form = {
      origin: { ...draft.origin },
      destination: { ...draft.destination },
      depart_after: departAfter,
      constraints: buildConstraints(chips, departAfter),
    };
  }
  return body;
}
