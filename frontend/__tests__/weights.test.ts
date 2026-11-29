import {
  DEFAULT_WEIGHTS,
  matchingPreset,
  normaliseWeights,
  PRESET_NAMES,
  PRESETS,
  presetWeights,
  setWeight,
  sumWeights,
  WEIGHT_KEYS,
} from '@/utils/weights';

const sumsToOne = (w: Parameters<typeof sumWeights>[0]) => expect(Math.abs(sumWeights(w) - 1)).toBeLessThan(1e-9);

describe('normaliseWeights', () => {
  it('has exactly the six contract keys', () => {
    expect(Object.keys(normaliseWeights(DEFAULT_WEIGHTS)).sort()).toEqual(
      ['cost', 'crowd', 'on_time', 'safety', 'time', 'walk'].sort(),
    );
  });

  it('keeps a set that already sums to 1', () => {
    expect(normaliseWeights(DEFAULT_WEIGHTS)).toEqual(DEFAULT_WEIGHTS);
  });

  it('scales any numbers to sum 1, keeping proportions', () => {
    const w = normaliseWeights({ time: 1, cost: 1, safety: 0, crowd: 0, walk: 0, on_time: 0 });
    expect(w).toMatchObject({ time: 0.5, cost: 0.5, walk: 0 });
    sumsToOne(w);
  });

  it('splits evenly when everything is zero', () => {
    sumsToOne(normaliseWeights({}));
    expect(normaliseWeights({}).time).toBeCloseTo(1 / 6, 3);
  });

  it('sums to 1 for many random inputs', () => {
    let seed = 7;
    const random = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
    for (let i = 0; i < 500; i += 1) {
      const w = normaliseWeights(Object.fromEntries(WEIGHT_KEYS.map((k) => [k, random()])));
      sumsToOne(w);
      WEIGHT_KEYS.forEach((k) => expect(w[k]).toBeGreaterThanOrEqual(0));
    }
  });
});

describe('setWeight (moving one slider)', () => {
  it('gives the slider its value and rescales the others in proportion', () => {
    const w = setWeight(DEFAULT_WEIGHTS, 'cost', 0.6);
    expect(w.cost).toBe(0.6);
    // time : safety was 0.25 : 0.15 and stays so
    expect(w.time / w.safety).toBeCloseTo(0.25 / 0.15, 2);
    sumsToOne(w);
  });

  it('handles the ends: 1 empties the others, 0 hands everything to them', () => {
    const all = setWeight(DEFAULT_WEIGHTS, 'safety', 1);
    expect(all).toEqual({ time: 0, cost: 0, safety: 1, crowd: 0, walk: 0, on_time: 0 });
    const none = setWeight(all, 'safety', 0);
    expect(none.safety).toBe(0);
    expect(none.time).toBeCloseTo(0.2, 3);
    sumsToOne(none);
  });

  it('clamps out-of-range values and stays at 1 through many moves', () => {
    let w = setWeight(DEFAULT_WEIGHTS, 'time', 7);
    expect(w.time).toBe(1);
    for (let i = 0; i < 300; i += 1) {
      w = setWeight(w, WEIGHT_KEYS[i % 6]!, ((i * 37) % 101) / 100);
      sumsToOne(w);
    }
  });
});

describe('presets (Frontend Guide §7)', () => {
  it('are the four from the guide and each sums to 1', () => {
    expect(PRESET_NAMES).toEqual(['cheapest', 'fastest', 'most_comfortable', 'safest']);
    expect(PRESETS.cheapest.cost).toBe(0.4);
    expect(PRESETS.fastest).toMatchObject({ time: 0.4, on_time: 0.25 });
    expect(PRESETS.most_comfortable.crowd).toBe(0.35);
    expect(PRESETS.safest.safety).toBe(0.4);
    PRESET_NAMES.forEach((name) => sumsToOne(presetWeights(name)));
  });

  it('prefers the presets from /v1/config and recognises the active one', () => {
    const fromConfig = { cheapest: { time: 0, cost: 1, safety: 0, crowd: 0, walk: 0, on_time: 0 } };
    expect(presetWeights('cheapest', fromConfig).cost).toBe(1);
    expect(matchingPreset(presetWeights('safest'))).toBe('safest');
    expect(matchingPreset(DEFAULT_WEIGHTS)).toBeNull();
  });
});
