// Placeholder for S07 (Phase 13): a summary of the raw response. Display only: nothing is computed here.
import { router } from 'expo-router';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { CrowdBadge } from '@/components/CrowdBadge';
import { EmptyOrErrorState } from '@/components/EmptyOrErrorState';
import { EstimateTag } from '@/components/EstimateTag';
import { AppText, Button, Card, Chip, Header, ListItem, ModeBadge, Row, Screen } from '@/components/ui';
import { WarningsBanner } from '@/components/WarningsBanner';
import { useConfig } from '@/hooks/useConfig';
import { reasonText, removedText } from '@/i18n/codes';
import { usePlan } from '@/store/plan';
import { usePrefs } from '@/store/prefs';
import type { Leg } from '@/types';
import { formatDistance, formatInr, formatMinutes, formatTime, localDigits } from '@/utils/format';

export default function Results() {
  const { t } = useTranslation();
  const lang = usePrefs((s) => s.language);
  const response = usePlan((s) => s.lastResults);
  const config = useConfig();
  const [raw, setRaw] = useState(false);

  const back = () => (router.canGoBack() ? router.back() : router.replace('/plan'));
  const header = <Header title={t('results.title')} onBack={back} />;

  if (!response) {
    return (
      <Screen testID="results" header={header}>
        <EmptyOrErrorState
          illustration="map"
          title={t('results.none')}
          actions={[{ label: t('common.back'), onPress: () => router.replace('/plan') }]}
        />
      </Screen>
    );
  }

  const warnings = response.warnings ?? [];
  const crowdEstimate = warnings.includes('crowd_is_estimate');
  const legName = (leg: Leg) =>
    `${t(`modes.${leg.mode}`)}${leg.route_short_name ? ` ${leg.route_short_name}` : ''}`;

  return (
    <Screen testID="results" header={header}>
      <AppText variant="small" muted>
        {t('results.preview')}
      </AppText>
      <Row>
        <AppText variant="caption" muted testID="result-status">
          {`${t('results.status')}: ${response.status} · ${response.request_id}`}
        </AppText>
        <AppText variant="caption" muted numeric>
          {t('results.latency', { ms: localDigits(String(response.latency_ms), lang) })}
        </AppText>
      </Row>
      <WarningsBanner warnings={warnings} />
      {response.explanation_text ? (
        <Card>
          <AppText testID="explanation">{response.explanation_text}</AppText>
        </Card>
      ) : null}

      <AppText variant="heading">{t('results.ranked')}</AppText>
      {(response.recommendations ?? []).length === 0 ? (
        <AppText muted>{t('results.noRoutes')}</AppText>
      ) : null}
      {(response.recommendations ?? []).map(({ rank, journey, metrics, reasons }) => (
        <Card key={journey.journey_id} testID="result-option" selected={rank === 1}>
          <Row style={{ justifyContent: 'space-between' }}>
            <AppText variant="heading">{t('results.rank', { rank: localDigits(String(rank), lang) })}</AppText>
            <AppText variant="title" numeric>
              {formatInr(metrics.total_cost_inr, lang, metrics.cost_is_estimate)}
            </AppText>
          </Row>
          {metrics.cost_is_estimate ? <EstimateTag /> : null}
          {journey.legs.map((leg) => (
            <Row key={leg.leg_id}>
              <ModeBadge mode={leg.mode} routeId={leg.route_id} label={legName(leg)} />
              <AppText variant="small" numeric muted>
                {`${formatTime(leg.depart, lang)} – ${formatTime(leg.arrive, lang)}`}
              </AppText>
            </Row>
          ))}
          <Row>
            <AppText weight="medium" numeric>
              {`${t('results.time')}: ${formatMinutes(metrics.time_min_p50, lang)}`}
            </AppText>
            {warnings.includes('delay_is_estimate') ? <EstimateTag /> : null}
          </Row>
          <AppText numeric>{`${t('results.walk')}: ${formatDistance(metrics.walk_m, lang)}`}</AppText>
          <CrowdBadge level={metrics.crowd_level} estimate={crowdEstimate} />
          <Row>
            {(reasons ?? []).map((code) => {
              const text = reasonText(code, t, lang, config.data?.show_p_on_time);
              return text ? <Chip key={code} label={text} icon="check" /> : null;
            })}
          </Row>
        </Card>
      ))}

      {(response.removed ?? []).length ? (
        <>
          <AppText variant="heading">{t('results.removed')}</AppText>
          <Card testID="result-removed">
            {(response.removed ?? []).map((item) => (
              <ListItem
                key={item.journey_id}
                icon="close-circle-outline"
                title={removedText(item.reason, t)}
                subtitle={item.journey_id}
              />
            ))}
          </Card>
        </>
      ) : null}

      <Button
        label={t('results.raw')}
        variant="ghost"
        icon={raw ? 'chevron-up' : 'chevron-down'}
        onPress={() => setRaw(!raw)}
        testID="result-raw"
      />
      {raw ? (
        <Card>
          <AppText variant="caption" selectable testID="raw-json">
            {JSON.stringify(response, null, 2)}
          </AppText>
        </Card>
      ) : null}
    </Screen>
  );
}
