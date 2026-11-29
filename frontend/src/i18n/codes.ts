// Codes from the response -> plain words (Frontend Guide §6). Unknown reason: nothing; unknown removed
// reason: "Not suitable"; unknown warning: the generic banner, the code only in the debug log.
import type { TFunction } from 'i18next';

import type { Language } from '@/types';
import { localDigits } from '@/utils/format';

const REASONS = ['cheapest', 'fastest', 'low_walk', 'safest', 'least_crowded', 'step_free'] as const;
const REMOVED = ['over_budget', 'too_late', 'over_walk_limit', 'low_on_time_prob'] as const;

/**
 * `showOnTime` is config.show_p_on_time: the NNpct_on_time reason states p_on_time, which is shown only once
 * it is calibrated (CLAUDE.md rule 9).
 */
export function reasonText(
  code: string,
  t: TFunction,
  lang: Language,
  showOnTime = false,
): string | null {
  const known = REASONS.find((r) => r === code);
  if (known) return t(`reasons.${known}`);
  const onTime = /^(\d{1,3})pct_on_time$/.exec(code);
  if (onTime && showOnTime) return t('reasons.on_time', { percent: localDigits(onTime[1]!, lang) });
  return null;
}

export function removedText(code: string, t: TFunction): string {
  const known = REMOVED.find((r) => r === code);
  return t(known ? `removedReasons.${known}` : 'removedReasons.generic');
}

// Agent 6 reason codes (app/agents/next_bus_whatif/next_bus_rule.py) plus the schedule one (Doc 2).
const NEXT_BUS = [
  'next_bus_less_crowded',
  'no_next_bus',
  'first_bus_not_crowded',
  'next_bus_not_less_crowded',
  'wait_too_long',
  'low_on_time_prob_if_wait',
  'too_late_if_wait',
  'over_budget_if_wait',
  'crowd_not_priority',
  'estimate_from_schedule',
] as const;

export function nextBusReasonText(code: string, t: TFunction): string {
  const known = NEXT_BUS.find((r) => r === code);
  return t(`nextbus.reasons.${known ?? 'generic'}`);
}

/** Frontend Guide §8: without live bus positions the advice rests on the timetable, and says so. */
export function isScheduleBased(reasonCode: string, warnings: readonly string[] = []): boolean {
  return reasonCode === 'estimate_from_schedule' || warnings.includes('live_bus_missing');
}

export type WarningKey =
  | 'estimates'
  | 'llm_parse_failed'
  | 'asr_unavailable'
  | 'asr_low_confidence'
  | 'live_bus_missing'
  | 'traffic_unavailable'
  | 'generic';

// Codes with their own line; every *_is_estimate shares one.
const OWN_LINE = [
  'llm_parse_failed',
  'asr_unavailable',
  'asr_low_confidence',
  'live_bus_missing',
  'traffic_unavailable',
] as const;

const ESTIMATE_CODES = [
  'crowd_is_estimate',
  'delay_is_estimate',
  'safety_is_estimate',
  'fare_is_estimate',
];

/** The banner lines for a response's warnings, each at most once; `unknown` goes to the debug log. */
export function warningKeys(codes: readonly string[]): { keys: WarningKey[]; unknown: string[] } {
  const keys = new Set<WarningKey>();
  const unknown: string[] = [];
  for (const code of codes) {
    const own = OWN_LINE.find((known) => known === code);
    if (ESTIMATE_CODES.includes(code)) keys.add('estimates');
    else if (own) keys.add(own);
    else {
      keys.add('generic');
      unknown.push(code);
    }
  }
  const order: WarningKey[] = [
    'asr_unavailable',
    'asr_low_confidence',
    'llm_parse_failed',
    'estimates',
    'live_bus_missing',
    'traffic_unavailable',
    'generic',
  ];
  return { keys: order.filter((k) => keys.has(k)), unknown };
}
