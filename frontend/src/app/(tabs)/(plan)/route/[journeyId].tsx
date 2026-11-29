// S08 Route detail: map, step by step, the numbers, how the trip starts and ends, and how it was estimated.
import { router, useLocalSearchParams } from 'expo-router';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { EmptyOrErrorState } from '@/components/EmptyOrErrorState';
import { LegTimeline } from '@/components/LegTimeline';
import { MapView } from '@/components/MapView';
import { MetricsCard } from '@/components/MetricsCard';
import { MileCard } from '@/components/MileCard';
import { ModelSheet } from '@/components/ModelSheet';
import { NextBusStrip } from '@/components/NextBusStrip';
import { AppText, Button, Card, Header, Screen } from '@/components/ui';
import { VariantSheet } from '@/components/VariantSheet';
import { WarningsBanner } from '@/components/WarningsBanner';
import { useConfig } from '@/hooks/useConfig';
import { useTripNames } from '@/hooks/useTripNames';
import { usePlan } from '@/store/plan';
import { usePrefs } from '@/store/prefs';
import { localDigits } from '@/utils/format';
import { findRecommendation, variantPair } from '@/utils/results';

export default function RouteDetail() {
  const { t } = useTranslation();
  const { journeyId } = useLocalSearchParams<{ journeyId: string }>();
  const lang = usePrefs((s) => s.language);
  const response = usePlan((s) => s.lastResults);
  const config = useConfig();
  const { startName, destinationName } = useTripNames();
  const [sheet, setSheet] = useState<'models' | 'variants' | null>(null);

  const back = () => (router.canGoBack() ? router.back() : router.replace('/results'));
  const recommendation = findRecommendation(response, journeyId);

  if (!response || !recommendation) {
    return (
      <Screen testID="route" header={<Header title={t('results.title')} onBack={back} />}>
        <EmptyOrErrorState
          illustration="map"
          title={t('route.missing')}
          actions={[{ label: t('route.backToResults'), onPress: () => router.replace('/results') }]}
        />
      </Screen>
    );
  }

  const { rank, journey } = recommendation;
  const warnings = response.warnings ?? [];
  const first = rank === 1;
  const pair = variantPair(response, recommendation);

  return (
    <Screen
      testID="route"
      header={
        <Header title={t('results.option', { rank: localDigits(String(rank), lang) })} onBack={back} />
      }
      footer={
        <>
          <Button
            testID="route-book"
            label={t('route.book')}
            icon="ticket-confirmation-outline"
            variant="cta"
            onPress={() => router.push(`/booking/${journey.journey_id}`)}
          />
          <AppText variant="caption" muted center>
            {t('booking.demo')}
          </AppText>
        </>
      }
    >
      <WarningsBanner warnings={warnings} />
      <MapView journey={journey} startName={startName} destinationName={destinationName} />
      {first && response.next_bus_advice ? (
        <Card>
          <NextBusStrip
            advice={response.next_bus_advice}
            warnings={warnings}
            onPress={() => router.push({ pathname: '/nextbus', params: { from: 'route' } })}
          />
        </Card>
      ) : null}
      <LegTimeline
        journey={journey}
        warnings={warnings}
        startName={startName}
        destinationName={destinationName}
      />
      <MetricsCard
        recommendation={recommendation}
        warnings={warnings}
        showOnTime={config.data?.show_p_on_time === true}
        leaveBy={first ? response.latest_safe_departure : null}
      />
      {journey.first_mile ? <MileCard end="first" mile={journey.first_mile} warnings={warnings} /> : null}
      {journey.last_mile ? <MileCard end="last" mile={journey.last_mile} warnings={warnings} /> : null}

      {pair ? (
        <Button
          testID="route-compare"
          label={t('route.compare')}
          icon="compare-horizontal"
          variant="secondary"
          onPress={() => setSheet('variants')}
        />
      ) : null}
      <Button
        testID="route-models"
        label={t('route.howEstimated')}
        icon="information-outline"
        variant="ghost"
        onPress={() => setSheet('models')}
      />

      <ModelSheet
        visible={sheet === 'models'}
        onClose={() => setSheet(null)}
        versions={recommendation.model_versions}
      />
      {pair ? (
        <VariantSheet
          visible={sheet === 'variants'}
          onClose={() => setSheet(null)}
          pair={pair}
          currentId={journey.journey_id}
          warnings={warnings}
          onView={(id) => {
            setSheet(null);
            router.setParams({ journeyId: id });
          }}
        />
      ) : null}
    </Screen>
  );
}
