// The one calculation the app is allowed to do (Frontend Guide §1 rule 2): keep the six weights summing to 1.
import type { Weights } from '@/types';

export const WEIGHT_KEYS = ['time', 'cost', 'safety', 'crowd', 'walk', 'on_time'] as const;
export type WeightKey = (typeof WEIGHT_KEYS)[number];

/** Used only until GET /v1/config answers; the backend owns the app defaults. */
export const DEFAULT_WEIGHTS: Weights = {
  time: 0.25,
  cost: 0.2,
  safety: 0.15,
  crowd: 0.15,
  walk: 0.15,
  on_time: 0.1,
};

/** Frontend Guide §7 starting values; config.slider_presets replaces them when present. */
export const PRESETS = {
  cheapest: { time: 0.15, cost: 0.4, safety: 0.1, crowd: 0.1, walk: 0.15, on_time: 0.1 },
  fastest: { time: 0.4, cost: 0.1, safety: 0.05, crowd: 0.1, walk: 0.1, on_time: 0.25 },
  most_comfortable: { time: 0.15, cost: 0.1, safety: 0.1, crowd: 0.35, walk: 0.2, on_time: 0.1 },
  safest: { time: 0.1, cost: 0.1, safety: 0.4, crowd: 0.15, walk: 0.1, on_time: 0.15 },
} as const satisfies Record<string, Weights>;

export type PresetName = keyof typeof PRESETS;
export const PRESET_NAMES = Object.keys(PRESETS) as PresetName[];

const SCALE = 10_000; // four decimals

const clamp01 = (v: number): number => (Number.isFinite(v) ? Math.min(1, Math.max(0, v)) : 0);

export function sumWeights(w: Weights): number {
  return WEIGHT_KEYS.reduce((total, k) => total + w[k], 0);
}

/**
 * Split `total` (an integer number of 1/SCALE units) over `keys` in proportion to `shares`
 * (largest remainder), so the parts add up to `total` exactly. All-zero shares split evenly.
 */
function apportion(keys: readonly WeightKey[], shares: number[], total: number): Map<WeightKey, number> {
  const sum = shares.reduce((a, b) => a + b, 0);
  const exact = keys.map((_, i) => (sum > 0 ? (shares[i]! / sum) * total : total / keys.length));
  const units = exact.map(Math.floor);
  let left = total - units.reduce((a, b) => a + b, 0);
  const order = exact
    .map((v, i) => ({ i, rest: v - Math.floor(v) }))
    .sort((a, b) => b.rest - a.rest || a.i - b.i);
  for (let n = 0; left > 0; n += 1, left -= 1) units[order[n % order.length]!.i]! += 1;
  return new Map(keys.map((k, i) => [k, units[i]!]));
}

function fromUnits(units: Map<WeightKey, number>): Weights {
  return Object.fromEntries(WEIGHT_KEYS.map((k) => [k, units.get(k)! / SCALE])) as unknown as Weights;
}

/** Any non-negative numbers -> six weights summing to 1 (four decimals). All zero -> equal weights. */
export function normaliseWeights(raw: Partial<Record<WeightKey, number>>): Weights {
  const shares = WEIGHT_KEYS.map((k) => clamp01(raw[k] ?? 0));
  return fromUnits(apportion(WEIGHT_KEYS, shares, SCALE));
}

/** Move one slider: it takes `value`, the other five keep their proportions and fill the rest. */
export function setWeight(weights: Weights, key: WeightKey, value: number): Weights {
  const own = Math.round(clamp01(value) * SCALE);
  const others = WEIGHT_KEYS.filter((k) => k !== key);
  const units = apportion(
    others,
    others.map((k) => clamp01(weights[k])),
    SCALE - own,
  );
  units.set(key, own);
  return fromUnits(units);
}

export function sameWeights(a: Weights, b: Weights): boolean {
  return WEIGHT_KEYS.every((k) => Math.abs(a[k] - b[k]) < 0.5 / SCALE);
}

export function presetWeights(
  name: PresetName,
  fromConfig?: Record<string, Weights> | null,
): Weights {
  return normaliseWeights(fromConfig?.[name] ?? PRESETS[name]);
}

export function matchingPreset(
  weights: Weights,
  fromConfig?: Record<string, Weights> | null,
): PresetName | null {
  return PRESET_NAMES.find((n) => sameWeights(weights, presetWeights(n, fromConfig))) ?? null;
}
