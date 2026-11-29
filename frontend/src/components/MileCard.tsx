// How the journey starts or ends (Frontend Guide §6, "Last-mile card"): walk or auto, distance, wait, fare
// and the chance of getting an auto.
import { useTranslation } from 'react-i18next';

import { useDistance, usePrefs } from '@/store/prefs';
import type { MileSegment } from '@/types';
import { formatInr, formatMinutes, formatPercent } from '@/utils/format';

import { EstimateTag } from './EstimateTag';
import { AppText, Card, DataRow, ModeBadge, Row } from './ui';

export function MileRows({ mile, warnings = [] }: { mile: MileSegment; warnings?: readonly string[] }) {
  const { t } = useTranslation();
  const lang = usePrefs((s) => s.language);
  const distance = useDistance();
  const road = mile.mode !== 'walk';
  const slowEstimate = road && warnings.includes('traffic_unavailable');
  const typical = mile.wait_p50_min ?? 0;
  const wait =
    mile.wait_p90_min != null
      ? t('route.waitRange', {
          typical: formatMinutes(typical, lang),
          most: formatMinutes(mile.wait_p90_min, lang),
        })
      : formatMinutes(typical, lang);
  return (
    <>
      <DataRow label={t('route.by')}>
        <ModeBadge mode={mile.mode} label={t(`modes.${mile.mode}`)} />
      </DataRow>
      <DataRow label={t('route.distance')} value={distance(mile.distance_m)} />
      <DataRow label={t('route.duration')} value={formatMinutes(mile.duration_min, lang)}>
        {slowEstimate ? <EstimateTag /> : null}
      </DataRow>
      {road ? <DataRow testID="mile-wait" label={t('route.wait')} value={wait} /> : null}
      <DataRow label={t('route.fare')} value={formatInr(mile.cost_inr, lang, road && mile.is_estimate === true)} />
      {road ? (
        <DataRow
          testID="mile-availability"
          label={t('route.availability')}
          value={
            mile.availability_prob == null
              ? t('route.unknown')
              : formatPercent(mile.availability_prob, lang)
          }
        >
          {mile.availability_prob == null ? null : <EstimateTag />}
        </DataRow>
      ) : null}
    </>
  );
}

export function MileCard({
  end,
  mile,
  warnings,
}: {
  end: 'first' | 'last';
  mile: MileSegment;
  warnings?: readonly string[];
}) {
  const { t } = useTranslation();
  return (
    <Card testID={`mile-${end}`}>
      <Row style={{ justifyContent: 'space-between' }}>
        <AppText variant="heading">{t(`route.${end}Mile`)}</AppText>
        {mile.is_estimate ? <EstimateTag /> : null}
      </Row>
      <MileRows mile={mile} warnings={warnings} />
    </Card>
  );
}
