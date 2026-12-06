// The /v1/plan body (Frontend Guide §7), compared with the backend's own fixtures.
import demoForm from '@mocks/fixtures/orchestrator_input_form.json';

import { buildPlanRequest } from '@/utils/request';
import { DEMO_NOW } from '@/utils/time';
import { sumWeights } from '@/utils/weights';

const hinjewadi = { lat: 18.5913, lon: 73.7389 };
const base = { language: 'en' as const, now: DEMO_NOW, userLocation: hinjewadi };

describe('buildPlanRequest', () => {
  it('builds a text request with no weights, no form and no user_id', () => {
    const body = buildPlanRequest({ ...base, inputType: 'text', text: '  to college by 9  ' });
    expect(body).toEqual({
      request_id: expect.stringMatching(/^r_[a-z0-9]{8}$/),
      input_type: 'text',
      language_hint: 'en',
      user_location: hinjewadi,
      now: DEMO_NOW,
      text: 'to college by 9',
    });
    expect(body).not.toHaveProperty('user_id');
  });

  it('never sends chips or places with a text or voice request', () => {
    const body = buildPlanRequest({
      ...base,
      inputType: 'text',
      text: 'hello',
      destination: { name: 'COEP', lat: 18.5293, lon: 73.8568 },
      chips: { maxCostInr: 100 },
    });
    expect(body).not.toHaveProperty('form');
  });

  it('sends ui_overrides.weights only when the sliders were used, normalised', () => {
    const body = buildPlanRequest({
      ...base,
      inputType: 'text',
      text: 'x',
      sliderWeights: { time: 2, cost: 2, safety: 0, crowd: 0, walk: 0, on_time: 0 },
    });
    expect(body.ui_overrides).toEqual({ weights: expect.objectContaining({ time: 0.5, cost: 0.5 }) });
    expect(sumWeights(body.ui_overrides!.weights!)).toBeCloseTo(1, 9);
  });

  it('sends night_mode only when the toggle was touched', () => {
    const touched = buildPlanRequest({ ...base, inputType: 'text', text: 'x', nightOverride: false });
    expect(touched.ui_overrides).toEqual({ night_mode: false });
    const untouched = buildPlanRequest({ ...base, inputType: 'text', text: 'x', nightOverride: null });
    expect(untouched).not.toHaveProperty('ui_overrides');
  });

  it('builds a voice request from the uploaded audio_url', () => {
    const body = buildPlanRequest({ ...base, inputType: 'voice', audioUrl: 'http://x/media/y', language: 'mr' });
    expect(body).toMatchObject({ input_type: 'voice', audio_url: 'http://x/media/y', language_hint: 'mr' });
    expect(body).not.toHaveProperty('text');
  });

  it('builds the demo form request as the backend fixture has it', () => {
    const body = buildPlanRequest({
      ...base,
      requestId: demoForm.request_id,
      inputType: 'form',
      origin: demoForm.form.origin,
      destination: demoForm.form.destination,
      chips: { maxCostInr: 100, arriveBy: '09:00', maxWalkM: 500 },
      sliderWeights: demoForm.ui_overrides.weights,
      nightOverride: false,
    });
    // min_p_on_time and modes_allowed are left to the backend's defaults.
    const { min_p_on_time, modes_allowed, ...constraints } = demoForm.form.constraints;
    expect(body).toEqual({ ...demoForm, form: { ...demoForm.form, constraints } });
  });

  it('leaves unset limits out and uses departAt when given', () => {
    const body = buildPlanRequest({
      ...base,
      inputType: 'form',
      origin: { name: 'A', ...hinjewadi },
      destination: { name: 'B', lat: 18.5293, lon: 73.8568 },
      chips: { maxCostInr: null, departAt: '08:15', arriveBy: '09:00' },
    });
    expect(body.form!.depart_after).toBe('2026-11-12T08:15:00+05:30');
    expect(body.form!.constraints).toEqual({ arrive_by: '2026-11-12T09:00:00+05:30' });
  });

  it('reuses a request_id for a clarification answer', () => {
    const body = buildPlanRequest({ ...base, inputType: 'text', text: 'COEP', requestId: 'r_abcd1234' });
    expect(body.request_id).toBe('r_abcd1234');
  });

  it('refuses incomplete requests', () => {
    expect(() => buildPlanRequest({ ...base, inputType: 'text', text: ' ' })).toThrow();
    expect(() => buildPlanRequest({ ...base, inputType: 'voice' })).toThrow();
    expect(() => buildPlanRequest({ ...base, inputType: 'form' })).toThrow();
  });
});
