// The numbers of one journey (S08): time, cost, walking, crowd, safety and accessibility, each estimate
// labelled. A value the response does not have reads "Unknown".
import { useTranslation } from 'react-i18next';

import { useDistance, usePrefs } from '@/store/prefs';
import type { Recommendation } from '@/types';
import { formatInr, formatMinutes, formatPercent, formatTime, localDigits } from '@/utils/format';
import { timeIsEstimate } from '@/utils/results';

import { CrowdBadge } from './CrowdBadge';
import { EstimateTag } from './EstimateTag';
import { SeatChance } from './SeatChance';
import { AppText, Card, DataRow } from './ui';

const FACTORS = ['lighting', 'activity', 'police_distance', 'user_reports'] as const;

export function MetricsCard({
  recommendation,
  warnings,
  showOnTime,
  leaveBy,
}: {
  recommendation: Recommendation;
  warnings: readonly string[];
  showOnTime: boolean;
  leaveBy?: string | null;
}) {
  const { t } = useTranslation();
  const lang = usePrefs((s) => s.language);
  const distance = useDistance();
  const { journey, metrics } = recommendation;
  const outOf100 = (v: number) => localDigits(`${Math.round(v * 100)}/100`, lang);
  const paidMiles = (
    [
      ['firstMileCost', journey.first_mile],
      // A one-leg journey has only first_mile; it is not shown twice.
      ['lastMileCost', journey.last_mile],
    ] as const
  ).flatMap(([key, mile]) => (mile && mile.mode !== 'walk' ? [{ key, mile }] : []));
  const factors = FACTORS.flatMap((key) => {
    const value = metrics.safety_factors?.[key];
    return value === undefined ? [] : [{ key, value }];
  });
  const stepFree = metrics.accessibility?.step_free;
  const footpath = metrics.accessibility?.footpath_quality;
  const timeEstimate = timeIsEstimate(journey, warnings);

  return (
    <Card testID="metrics-card">
      <AppText variant="heading">{t('route.details')}</AppText>

      <DataRow label={t('route.timeTypical')} value={formatMinutes(metrics.time_min_p50, lang)}>
        {timeEstimate ? <EstimateTag /> : null}
      </DataRow>
      <DataRow
        label={t('route.timeSlow')}
        value={t('results.upTo', { time: formatMinutes(metrics.time_min_p90, lang) })}
      >
        {timeEstimate ? <EstimateTag /> : null}
      </DataRow>
      {showOnTime ? (
        <DataRow label={t('route.onTimeChance')} value={formatPercent(metrics.p_on_time, lang)}>
          <EstimateTag />
        </DataRow>
      ) : leaveBy ? (
        <DataRow label={t('route.leaveBy')} value={formatTime(leaveBy, lang)} />
      ) : null}

      <DataRow
        testID="metric-cost"
        label={t('route.totalCost')}
        value={formatInr(metrics.total_cost_inr, lang, metrics.cost_is_estimate)}
      >
        {metrics.cost_is_estimate ? <EstimateTag /> : null}
      </DataRow>
      {paidMiles.map(({ key, mile }) => (
        <DataRow
          key={key}
          testID={`metric-${key}`}
          label={t(`route.${key}`, { mode: t(`modes.${mile.mode}`) })}
          value={formatInr(mile.cost_inr, lang, mile.is_estimate === true)}
        >
          {mile.is_estimate ? <EstimateTag /> : null}
        </DataRow>
      ))}

      <DataRow label={t('route.walking')} value={distance(metrics.walk_m)} />

      <DataRow label={t('route.crowd')}>
        <CrowdBadge level={metrics.crowd_level} estimate />
      </DataRow>
      <SeatChance value={metrics.seat_chance} />

      <DataRow testID="metric-safety" label={t('route.safety')} value={outOf100(metrics.safety_score)}>
        <EstimateTag />
      </DataRow>
      <AppText variant="caption" muted>
        {t('route.safetyScale')}
      </AppText>
      {factors.map(({ key, value }) => (
        <DataRow
          key={key}
          testID={`factor-${key}`}
          label={t(`route.factors.${key}`)}
          value={outOf100(value)}
        />
      ))}

      <DataRow
        testID="metric-step-free"
        label={t('route.stepFree')}
        value={t(stepFree == null ? 'route.unknown' : stepFree ? 'route.yes' : 'route.no')}
      />
      <DataRow
        testID="metric-footpath"
        label={t('route.footpath')}
        value={t(footpath ? `route.quality.${footpath}` : 'route.unknown')}
      />
    </Card>
  );
}
