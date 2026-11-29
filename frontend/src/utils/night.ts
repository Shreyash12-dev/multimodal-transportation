// Night mode as the backend decides it (app/agents/orchestrator/parse.py), so the app shows the priorities
// that will really be used: the toggle wins, then the saved setting, then sunset. Sliders beat the night
// profile; the night profile beats saved priorities. The app never sends the night weights itself.
import type { LatLon, NightMode, Weights } from '@/types';

import { isNight } from './sun';

export function nightActive(
  override: boolean | null | undefined,
  mode: NightMode,
  at: string,
  point: LatLon,
): boolean {
  if (override != null) return override;
  if (mode === 'on') return true;
  if (mode === 'off') return false;
  return isNight(at, point.lat, point.lon);
}

export function effectiveWeights({
  sliders,
  night,
  nightWeights,
  saved,
}: {
  sliders: Weights | null | undefined;
  night: boolean;
  /** config.night_weights. */
  nightWeights: Weights | null | undefined;
  saved: Weights;
}): { weights: Weights; source: 'sliders' | 'night' | 'saved' } {
  if (sliders) return { weights: sliders, source: 'sliders' };
  if (night && nightWeights) return { weights: nightWeights, source: 'night' };
  return { weights: saved, source: 'saved' };
}
