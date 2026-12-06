// The re-plan request builder and what the store remembers about the request behind the results.
import { usePlan } from '@/store/plan';
import type { OrchestratorInput } from '@/types';
import { buildReplan, dropsStatedLimits, type ReplanSource } from '@/utils/replan';
import { isNoRoute, variantPair } from '@/utils/results';

import { demoResponse, formRequest, textRequest } from './helpers/app';

const NOW = '2026-11-12T07:45:00+05:30';
const source = (request: OrchestratorInput | null): ReplanSource => ({
  request,
  response: demoResponse(),
  startName: 'My location',
  destinationName: 'Destination',
});
const build = (request: OrchestratorInput | null, change = {}) =>
  buildReplan(source(request), { now: NOW, requestId: 'r_new00001', ...change })!;

describe('buildReplan', () => {
  it('moves "leave now" to the new time on a refresh', () => {
    expect(build(formRequest())).toEqual({
      ...formRequest(),
      request_id: 'r_new00001',
      now: NOW,
      form: { ...formRequest().form!, depart_after: NOW },
    });
  });

  it('keeps a chosen later departure until it has passed', () => {
    const later = formRequest();
    later.form!.depart_after = '2026-11-12T08:30:00+05:30';
    expect(build(later).form!.depart_after).toBe('2026-11-12T08:30:00+05:30');
    expect(build(later, { now: '2026-11-12T08:40:00+05:30' }).form!.depart_after).toBe(
      '2026-11-12T08:40:00+05:30',
    );
  });

  it('normalises new weights and keeps the form', () => {
    const out = build(formRequest(), {
      weights: { time: 1, cost: 1, safety: 0, crowd: 0, walk: 0, on_time: 0 },
    });
    expect(out.input_type).toBe('form');
    expect(out.ui_overrides!.weights).toEqual({ time: 0.5, cost: 0.5, safety: 0, crowd: 0, walk: 0, on_time: 0 });
  });

  it('sends typed words again, with the weights, so the stated limits survive', () => {
    const weights = { time: 0.15, cost: 0.4, safety: 0.1, crowd: 0.1, walk: 0.15, on_time: 0.1 };
    const out = build(textRequest(), { weights });
    expect(out).toMatchObject({ input_type: 'text', text: 'Rs 100, college by 9 AM', ui_overrides: { weights } });
    expect(out).not.toHaveProperty('form');
  });

  it('sends a spoken request again as its transcript, or as the recording without one', () => {
    const voice: OrchestratorInput = {
      ...textRequest(),
      input_type: 'voice',
      text: undefined,
      audio_url: '/media/a',
    };
    const heard = { ...source(voice), response: demoResponse({ transcript: 'college by 9' }) };
    expect(buildReplan(heard, { now: NOW, language: 'mr' })).toMatchObject({
      input_type: 'text',
      text: 'college by 9',
      language_hint: 'mr',
    });
    expect(build(voice)).toMatchObject({ input_type: 'voice', audio_url: '/media/a' });
  });

  it('needs a form for a new budget, built from the best journey when the request had none', () => {
    const out = build(textRequest(), { maxCostInr: 150 });
    expect(out.input_type).toBe('form');
    expect(out.form!.constraints).toEqual({ max_cost_inr: 150 });
    expect(out.form!.destination).toEqual({ name: 'COEP', lat: 18.5293, lon: 73.8568 });
    expect(out).not.toHaveProperty('text');
  });

  it('still works when the request is no longer known', () => {
    expect(build(null)).toMatchObject({ input_type: 'form', language_hint: 'en', now: NOW });
    expect(buildReplan({ ...source(null), response: demoResponse({ recommendations: [] }) }, { now: NOW })).toBeNull();
  });

  it('makes a new request_id every time', () => {
    const ids = [1, 2].map(() => buildReplan(source(formRequest()), { now: NOW })!.request_id);
    expect(ids[0]).toMatch(/^r_[a-z0-9]{8}$/);
    expect(new Set([...ids, 'r_8f21']).size).toBe(3);
  });

  it('knows which re-plans cannot repeat the stated limits', () => {
    expect([formRequest(), textRequest(), null].map(dropsStatedLimits)).toEqual([false, true, true]);
  });
});

describe('response helpers', () => {
  it('sees the no-route state: every recommendation is also removed', () => {
    expect(isNoRoute(demoResponse())).toBe(false);
    expect(isNoRoute(demoResponse({ recommendations: [] }))).toBe(true);
    const all = demoResponse().recommendations!.map((r) => ({
      journey_id: r.journey.journey_id,
      reason: 'over_budget',
    }));
    expect(isNoRoute(demoResponse({ removed: all }))).toBe(true);
    expect(isNoRoute(demoResponse({ removed: all.slice(1) }))).toBe(false);
  });

  it('pairs variants through variant_of only, from either side', () => {
    const response = demoResponse();
    const [walk, auto] = response.recommendations!;
    expect(variantPair(response, walk!)).toBeNull();
    auto!.journey.variant_of = 'j_001';
    for (const chosen of [walk!, auto!]) {
      const pair = variantPair(response, chosen)!;
      expect([pair.walk.journey.journey_id, pair.auto.journey.journey_id, pair.ends]).toEqual([
        'j_001',
        'j_002',
        ['last'],
      ]);
    }
  });
});

describe('the request behind the results', () => {
  const ok = (request_id: string) => demoResponse({ request_id });
  const question = (request_id: string) => ({
    request_id,
    language: 'en' as const,
    status: 'clarify' as const,
    clarification_question: 'Where?',
    latency_ms: 1,
  });
  beforeEach(() => usePlan.getState().reset());

  it('is the request that was answered with routes, not a later one that failed', () => {
    usePlan.getState().sent(formRequest());
    usePlan.getState().answered(ok('r_8f21'));
    usePlan.getState().sent({ ...formRequest(), request_id: 'r_next0001' });
    usePlan.getState().answered({ request_id: 'r_next0001', language: 'en', status: 'error', latency_ms: 1 });
    expect(usePlan.getState().lastResultsRequest!.request_id).toBe('r_8f21');
  });

  it('keeps the words of a question and its answer together', () => {
    const first = textRequest();
    usePlan.getState().sent(first);
    usePlan.getState().answered(question('r_8f21'));
    const answer = { ...first, text: 'COEP' };
    usePlan.getState().sent(answer);
    // a retry of the same answer adds nothing
    usePlan.getState().sent(answer);
    usePlan.getState().answered(ok('r_8f21'));
    expect(usePlan.getState().lastResultsRequest!.text).toBe('Rs 100, college by 9 AM COEP');
    expect(usePlan.getState().currentRequest!.text).toBe('COEP');
  });

  it('starts afresh with a new request', () => {
    usePlan.getState().sent(textRequest());
    usePlan.getState().sent({ ...textRequest(), request_id: 'r_other001', text: 'Swargate' });
    usePlan.getState().answered(ok('r_other001'));
    expect(usePlan.getState().lastResultsRequest!.text).toBe('Swargate');
  });
});
