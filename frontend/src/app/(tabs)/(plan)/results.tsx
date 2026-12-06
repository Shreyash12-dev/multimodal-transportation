// S07 Results: the ranked journeys, what was removed, and the explanation. Display only: the order, scores,
// reasons and fares are the backend's.
import { router } from 'expo-router';
import { useCallback, useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';

import { WEB_DEMO } from '@/api/config';
import { BudgetSheet } from '@/components/BudgetSheet';
import { EmptyOrErrorState } from '@/components/EmptyOrErrorState';
import { JourneyCard } from '@/components/JourneyCard';
import { LoadingStages } from '@/components/LoadingStages';
import { ModeStrip } from '@/components/ModeStrip';
import { ResultsSummary } from '@/components/ResultsSummary';
import { SpeakerButton } from '@/components/SpeakerButton';
import {
  AppText,
  Button,
  Card,
  CardList,
  Header,
  IconButton,
  ListItem,
  Row,
  Screen,
  SegmentedTabs,
} from '@/components/ui';
import { WarningsBanner } from '@/components/WarningsBanner';
import { WeightsSheet } from '@/components/WeightsSheet';
import { useConfig } from '@/hooks/useConfig';
import { useOnline } from '@/hooks/useOnline';
import { useReplan } from '@/hooks/useReplan';
import { useTripNames } from '@/hooks/useTripNames';
import { removedText } from '@/i18n/codes';
import { LANGUAGE_NAMES } from '@/i18n/content';
import { usePlan } from '@/store/plan';
import { usePrefs } from '@/store/prefs';
import type { Language, Recommendation, Removed, Weights } from '@/types';
import { effectiveWeights, nightActive } from '@/utils/night';
import { findRecommendation, isNoRoute, removedLabel, removedReason } from '@/utils/results';
import { nowIso } from '@/utils/time';
import { normaliseWeights, WEIGHT_KEYS } from '@/utils/weights';

type Tab = 'ranked' | 'removed' | 'whatif';
type ResultRow = { kind: 'ranked'; recommendation: Recommendation } | { kind: 'removed'; item: Removed };

const LANGUAGES: Language[] = ['en', 'hi', 'mr'];
const sameWeights = (a: Weights, b: Weights) => WEIGHT_KEYS.every((k) => a[k] === b[k]);

export default function Results() {
  const { t } = useTranslation();
  const language = usePrefs((s) => s.language);
  const savedWeights = usePrefs((s) => s.weights);
  const nightMode = usePrefs((s) => s.nightMode);
  const response = usePlan((s) => s.lastResults);
  const request = usePlan((s) => s.lastResultsRequest);
  const sliderWeights = usePlan((s) => s.sliderWeights);
  const config = useConfig();
  const online = useOnline();
  const { destinationName } = useTripNames();
  const replan = useReplan();

  const [tab, setTab] = useState<Tab>('ranked');
  const [pulled, setPulled] = useState(false);
  const [draft, setDraft] = useState<Weights | null>(null);
  const [budgetOpen, setBudgetOpen] = useState(false);

  const showOnTime = config.data?.show_p_on_time === true;
  const back = () => (router.canGoBack() ? router.back() : router.replace('/plan'));

  const openRoute = useCallback((journeyId: string) => {
    usePlan.getState().selectJourney(journeyId);
    router.push(`/route/${journeyId}`);
  }, []);
  const openNextBus = useCallback(() => router.push('/nextbus'), []);
  const rows = useMemo<ResultRow[]>(
    () =>
      tab === 'removed'
        ? (response?.removed ?? []).map((item) => ({ kind: 'removed', item }))
        : (response?.recommendations ?? []).map((recommendation) => ({ kind: 'ranked', recommendation })),
    [response, tab],
  );

  if (!response) {
    return (
      <Screen testID="results" header={<Header title={t('results.title')} onBack={back} />}>
        <EmptyOrErrorState
          illustration="map"
          title={t('results.none')}
          actions={[{ label: t('common.back'), onPress: () => router.replace('/plan') }]}
        />
      </Screen>
    );
  }

  const warnings = response.warnings ?? [];
  const noRoute = isNoRoute(response);
  const hasWhatIf = (response.what_if ?? []).length > 0;
  // The priorities this answer was ranked with, as the backend chose them.
  const where = request?.user_location ?? request?.form?.origin;
  const night = where
    ? nightActive(
        request?.ui_overrides?.night_mode,
        nightMode,
        request?.form?.depart_after ?? request?.now ?? nowIso(false),
        where,
      )
    : false;
  const askedWeights = effectiveWeights({
    sliders: request?.ui_overrides?.weights ?? sliderWeights,
    night,
    nightWeights: config.data?.night_weights,
    saved: savedWeights,
  }).weights;
  const editWords = (words: string) => {
    usePlan.getState().dismissClarify();
    usePlan.getState().setInputType('text');
    usePlan.getState().setText(words);
    router.dismissTo('/plan');
  };

  const refresh = () => {
    if (!online) return;
    setPulled(true);
    replan.send({});
  };
  const again = (change: Parameters<typeof replan.send>[0]) => {
    setPulled(false);
    replan.send(change);
  };
  const chooseLanguage = (next: Language) => {
    if (next === language) return;
    usePrefs.getState().setLanguage(next);
    // The explanation is written by the backend, so ask for it again.
    again({ language: next });
  };
  const editWeights = () => setDraft(askedWeights);
  const applyWeights = () => {
    const next = draft;
    setDraft(null);
    if (!next || sameWeights(normaliseWeights(next), normaliseWeights(askedWeights))) return;
    usePlan.getState().setSliderWeights(next);
    again({ weights: next });
  };

  const renderRow = (row: ResultRow) => {
    if (row.kind === 'ranked') {
      const { recommendation } = row;
      const first = recommendation.rank === 1;
      return (
        <JourneyCard
          recommendation={recommendation}
          warnings={warnings}
          showOnTime={showOnTime}
          leaveBy={first ? response.latest_safe_departure : null}
          nextBus={first ? response.next_bus_advice : null}
          removedCode={removedReason(response, recommendation.journey.journey_id)}
          onOpen={openRoute}
          onNextBus={openNextBus}
        />
      );
    }
    const { journey_id: id, reason } = row.item;
    // The response names each removed option (modes, route names); a closest option also has its legs.
    const known = findRecommendation(response, id);
    const name = removedLabel(row.item, (mode) => t(`modes.${mode}`));
    return (
      <Card testID={`removed-${id}`}>
        <ListItem
          icon="close-circle-outline"
          title={name ?? removedText(reason, t)}
          subtitle={name ? removedText(reason, t) : t('results.removedRef', { id })}
        />
        {known ? <ModeStrip legs={known.journey.legs} warnings={warnings} /> : null}
      </Card>
    );
  };

  const explanation = response.explanation_text ? (
    <>
      <AppText testID="explanation">{response.explanation_text}</AppText>
      {response.audio_url ? (
        <SpeakerButton url={response.audio_url} label={t('results.playExplanation')} />
      ) : null}
    </>
  ) : null;

  const top = (
    <>
      <SegmentedTabs<Language>
        value={language}
        onChange={chooseLanguage}
        options={LANGUAGES.map((value) => ({
          value,
          label: LANGUAGE_NAMES[value],
          disabled: replan.pending,
        }))}
      />
      <ResultsSummary
        request={request}
        response={response}
        destinationName={destinationName}
        presets={config.data?.slider_presets}
        onEditWords={editWords}
      />
      {WEB_DEMO ? (
        <AppText variant="caption" muted testID="demo-recorded">
          {t('demo.recorded')}
        </AppText>
      ) : null}
      {!online ? (
        <EmptyOrErrorState testID="offline" icon="cloud-off-outline" title={t('errors.offline')} />
      ) : null}
      {replan.pending ? <LoadingStages /> : null}
      {replan.failure ? (
        <EmptyOrErrorState
          testID="replan-error"
          title={t('errors.title')}
          message={replan.failure}
          actions={[
            { label: t('common.retry'), onPress: replan.retry, testID: 'replan-retry', disabled: !online },
          ]}
        />
      ) : null}
      <WarningsBanner warnings={warnings} />

      {noRoute ? (
        <Card testID="no-route">
          <AppText variant="heading">{t('results.noRouteTitle')}</AppText>
          {explanation}
          {(response.recommendations ?? []).length > 0 ? (
            <AppText variant="small" muted>
              {t('results.closest')}
            </AppText>
          ) : null}
          <Button
            testID="raise-budget"
            label={t('results.raiseBudget')}
            icon="cash-plus"
            variant="cta"
            disabled={!online || replan.pending}
            onPress={() => setBudgetOpen(true)}
          />
          <Button
            testID="edit-weights"
            label={t('results.editWeights')}
            icon="tune-variant"
            variant="secondary"
            disabled={!online || replan.pending}
            onPress={editWeights}
          />
        </Card>
      ) : explanation ? (
        <Card testID="explanation-card">{explanation}</Card>
      ) : null}

      <SegmentedTabs<Tab>
        value={tab}
        onChange={(next) => (next === 'whatif' ? router.push('/whatif') : setTab(next))}
        options={[
          { value: 'ranked', label: t('results.ranked') },
          { value: 'removed', label: t('results.removed') },
          { value: 'whatif', label: t('results.whatif'), disabled: !hasWhatIf },
        ]}
      />
    </>
  );

  return (
    <Screen
      testID="results"
      scroll={false}
      header={
        <Header
          title={t('results.title')}
          onBack={back}
          action={
            <Row wrap={false}>
              <IconButton
                testID="results-refresh"
                icon="refresh"
                label={t('results.refresh')}
                variant="plain"
                disabled={!online || replan.pending}
                onPress={refresh}
              />
              <IconButton
                testID="results-weights"
                icon="tune-variant"
                label={t('weights.title')}
                variant="plain"
                disabled={replan.pending}
                onPress={editWeights}
              />
            </Row>
          }
        />
      }
    >
      <CardList<ResultRow>
        // A new answer starts from the top.
        key={response.request_id}
        testID="results-list"
        data={rows}
        keyOf={(row) =>
          row.kind === 'ranked' ? row.recommendation.journey.journey_id : `removed-${row.item.journey_id}`
        }
        renderCard={renderRow}
        header={top}
        empty={
          <AppText muted center testID="list-empty">
            {t(tab === 'removed' ? 'results.noneRemoved' : 'results.noRoutes')}
          </AppText>
        }
        refreshing={pulled && replan.pending}
        onRefresh={refresh}
      />

      <WeightsSheet
        visible={draft !== null}
        value={draft ?? askedWeights}
        presets={config.data?.slider_presets}
        onChange={setDraft}
        onClose={() => setDraft(null)}
        onDone={applyWeights}
        doneLabel={t('results.applyWeights')}
      />
      <BudgetSheet
        visible={budgetOpen}
        current={request?.form?.constraints?.max_cost_inr}
        onClose={() => setBudgetOpen(false)}
        onApply={(maxCostInr) => {
          usePlan.getState().setChips({ maxCostInr });
          again({ maxCostInr });
        }}
      />
    </Screen>
  );
}
