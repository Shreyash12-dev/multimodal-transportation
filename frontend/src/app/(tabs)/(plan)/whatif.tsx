// S10 What-if: the best route at other departure times. "Use this time" plans again as a form with that
// departure and opens fresh Results.
import { router } from 'expo-router';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { WEB_DEMO } from '@/api/config';
import { CrowdBadge } from '@/components/CrowdBadge';
import { EmptyOrErrorState } from '@/components/EmptyOrErrorState';
import { EstimateTag } from '@/components/EstimateTag';
import { FullVersionCard } from '@/components/FullVersionCard';
import { AppText, Button, Card, DataRow, SegmentedTabs, SheetScreen } from '@/components/ui';
import { useConfig } from '@/hooks/useConfig';
import { useOnline } from '@/hooks/useOnline';
import { useReplan } from '@/hooks/useReplan';
import { usePlan } from '@/store/plan';
import { usePrefs } from '@/store/prefs';
import { formatInr, formatMinutes, formatPercent, formatTime } from '@/utils/format';
import { dropsStatedLimits } from '@/utils/replan';
import { timeIsEstimate } from '@/utils/results';

export default function WhatIf() {
  const { t } = useTranslation();
  const lang = usePrefs((s) => s.language);
  const response = usePlan((s) => s.lastResults);
  const request = usePlan((s) => s.lastResultsRequest);
  const config = useConfig();
  const online = useOnline();
  const [chosen, setChosen] = useState('0');
  const replan = useReplan({ onResults: () => router.dismissTo('/results') });

  const close = () => (router.canGoBack() ? router.back() : router.replace('/results'));
  const items = response?.what_if ?? [];
  const item = items[Number(chosen)] ?? items[0];

  if (!response || !item) {
    return (
      <SheetScreen testID="whatif" title={t('whatif.title')} onClose={close}>
        <EmptyOrErrorState icon="clock-outline" title={t('whatif.none')} />
      </SheetScreen>
    );
  }

  const best = response.recommendations?.[0];
  const warnings = response.warnings ?? [];
  const timeEstimate = best ? timeIsEstimate(best.journey, warnings) : false;
  const costEstimate = best?.metrics.cost_is_estimate === true;

  return (
    <SheetScreen
      testID="whatif"
      title={t('whatif.title')}
      onClose={close}
      footer={
        <Button
          testID="use-time"
          label={t('whatif.use')}
          icon="clock-check-outline"
          variant="cta"
          busy={replan.pending}
          disabled={!online || WEB_DEMO}
          onPress={() => replan.send({ departAfter: item.depart })}
        />
      }
    >
      <AppText variant="small" muted>
        {t('whatif.subtitle')}
      </AppText>
      <SegmentedTabs
        value={chosen}
        onChange={setChosen}
        // The labels come from the backend, in the language of the plan.
        options={items.map((option, index) => ({ value: String(index), label: option.label }))}
      />
      <Card testID="whatif-option">
        <DataRow testID="whatif-depart" label={t('whatif.depart')} value={formatTime(item.depart, lang)} />
        <DataRow testID="whatif-time" label={t('whatif.time')} value={formatMinutes(item.time_min, lang)}>
          {timeEstimate ? <EstimateTag /> : null}
        </DataRow>
        <DataRow
          testID="whatif-cost"
          label={t('whatif.cost')}
          value={formatInr(item.cost_inr, lang, costEstimate)}
        >
          {costEstimate ? <EstimateTag /> : null}
        </DataRow>
        <DataRow label={t('whatif.crowd')}>
          <CrowdBadge level={item.crowd_level} estimate />
        </DataRow>
        {config.data?.show_p_on_time === true && item.p_on_time != null ? (
          <DataRow
            testID="whatif-on-time"
            label={t('whatif.onTime')}
            value={formatPercent(item.p_on_time, lang)}
          >
            <EstimateTag />
          </DataRow>
        ) : null}
      </Card>
      {response.latest_safe_departure ? (
        <AppText weight="semibold" numeric testID="latest-safe">
          {t('whatif.latest', { time: formatTime(response.latest_safe_departure, lang) })}
        </AppText>
      ) : null}
      {WEB_DEMO ? <FullVersionCard testID="whatif-full" textKey="demo.whatif" /> : null}
      {!WEB_DEMO && dropsStatedLimits(request) ? (
        <AppText variant="small" muted testID="limits-lost">
          {t('whatif.limitsLost')}
        </AppText>
      ) : null}
      {replan.failure ? (
        <EmptyOrErrorState
          testID="replan-error"
          title={t('errors.title')}
          message={replan.failure}
          actions={[
            {
              label: t('common.retry'),
              onPress: replan.retry,
              variant: 'secondary',
              testID: 'replan-retry',
              disabled: !online,
            },
          ]}
        />
      ) : null}
    </SheetScreen>
  );
}
