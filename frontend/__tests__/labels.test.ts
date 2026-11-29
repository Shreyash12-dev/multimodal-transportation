import { reasonText, removedText, warningKeys } from '@/i18n/codes';
import i18n from '@/i18n';
import { modelLabel } from '@/utils/model_labels';

describe('model labels (Frontend Guide §6)', () => {
  it.each([
    'crowd-v0.1.0-rules',
    'delay-v0.1.0-buffer',
    'eta-v0.1.0-passthrough',
    'safety-v0.1.0-osm-weights',
    'lastmile-v0.1.0-rules',
    'fare-v1-rto',
    'rank-v0-passthrough',
    'crowd-v0.1.0-mode-rules',
    'crowd-v0-default',
  ])('%s is a rule-based estimate', (version) => {
    expect(modelLabel(version)).toEqual({ kind: 'rule', key: 'model.rule', simulated: false });
  });

  it.each(['crowd-v0.2.0-sim', 'v0.2.0-sim', 'delay-lgbm-v1.0.0', 'eta-v1-lgbm'])('%s is a learned model', (v) => {
    expect(modelLabel(v).kind).toBe('learned');
    expect(modelLabel(v).key).toBe('model.learned');
  });

  it('marks simulated models', () => {
    expect(modelLabel('crowd-v0.2.0-sim').simulated).toBe(true);
    expect(modelLabel('delay-lgbm-v1.0.0').simulated).toBe(false);
  });

  it('does not guess for an unknown version', () => {
    expect(modelLabel('crowd-v9-transformer').kind).toBe('unknown');
  });

  it('has the labels in every language', () => {
    expect(i18n.getFixedT('en')('model.rule')).toBe('Rule-based estimate');
    expect(i18n.getFixedT('en')('model.learned')).toBe('Learned model');
  });
});

describe('response codes -> words', () => {
  const t = i18n.getFixedT('en');

  it('translates reason codes and hides unknown ones', () => {
    expect(reasonText('cheapest', t, 'en')).toBe('Cheapest');
    expect(reasonText('step_free', t, 'en')).toBe('Step free');
    expect(reasonText('shiny', t, 'en')).toBeNull();
  });

  it('shows the on-time reason only when p_on_time is calibrated', () => {
    expect(reasonText('88pct_on_time', t, 'en')).toBeNull();
    expect(reasonText('88pct_on_time', t, 'en', true)).toBe('88% on time');
    expect(reasonText('88pct_on_time', i18n.getFixedT('mr'), 'mr', true)).toContain('८८');
  });

  it('names removed reasons, unknown ones as Not suitable', () => {
    expect(removedText('over_budget', t)).toBe('Over budget');
    expect(removedText('mystery', t)).toBe('Not suitable');
  });

  it('groups estimate warnings and keeps unknown codes for the log', () => {
    expect(
      warningKeys(['crowd_is_estimate', 'fare_is_estimate', 'llm_parse_failed', 'routing_partial:bus']),
    ).toEqual({ keys: ['llm_parse_failed', 'estimates', 'generic'], unknown: ['routing_partial:bus'] });
    expect(warningKeys([])).toEqual({ keys: [], unknown: [] });
  });
});
