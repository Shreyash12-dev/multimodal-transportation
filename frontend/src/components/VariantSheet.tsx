// The walk and auto versions of a journey side by side (S08 "Compare variants"), as the response gives them.
import { useTranslation } from 'react-i18next';

import { useDistance, usePrefs } from '@/store/prefs';
import { formatInr, formatMinutes } from '@/utils/format';
import type { VariantPair } from '@/utils/results';

import { EstimateTag } from './EstimateTag';
import { MileRows } from './MileCard';
import { AppText, BottomSheet, Button, Card, DataRow, Row, Tag } from './ui';

export function VariantSheet({
  visible,
  onClose,
  pair,
  currentId,
  warnings,
  onView,
}: {
  visible: boolean;
  onClose: () => void;
  pair: VariantPair;
  currentId: string;
  warnings: readonly string[];
  onView: (journeyId: string) => void;
}) {
  const { t } = useTranslation();
  const lang = usePrefs((s) => s.language);
  const distance = useDistance();
  return (
    <BottomSheet visible={visible} title={t('route.compareTitle')} onClose={onClose}>
      {(['walk', 'auto'] as const).map((kind) => {
        const { journey, metrics } = pair[kind];
        const current = journey.journey_id === currentId;
        return (
          <Card key={kind} testID={`variant-${kind}`} selected={current}>
            <Row style={{ justifyContent: 'space-between' }}>
              <AppText variant="heading">{t(`route.${kind}Version`)}</AppText>
              {current ? <Tag icon="eye-outline" label={t('route.shownNow')} /> : null}
            </Row>
            {pair.ends.map((end) => {
              const mile = end === 'first' ? journey.first_mile : journey.last_mile;
              return mile ? (
                <Card key={end}>
                  <AppText weight="semibold">{t(`route.${end}Mile`)}</AppText>
                  <MileRows mile={mile} warnings={warnings} />
                </Card>
              ) : null;
            })}
            <DataRow label={t('route.timeTypical')} value={formatMinutes(metrics.time_min_p50, lang)} />
            <DataRow
              label={t('route.totalCost')}
              value={formatInr(metrics.total_cost_inr, lang, metrics.cost_is_estimate)}
            >
              {metrics.cost_is_estimate ? <EstimateTag /> : null}
            </DataRow>
            <DataRow label={t('route.walking')} value={distance(metrics.walk_m)} />
            {current ? null : (
              <Button
                testID={`variant-view-${kind}`}
                label={t('route.viewThis')}
                variant="secondary"
                onPress={() => onView(journey.journey_id)}
              />
            )}
          </Card>
        );
      })}
    </BottomSheet>
  );
}
