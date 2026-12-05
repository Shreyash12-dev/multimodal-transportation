// S05: the hub. Chat, voice and form input; clarify, loading and error states.
import { useMutation } from '@tanstack/react-query';
import { router } from 'expo-router';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { View } from 'react-native';

import { USE_MOCKS, WEB_DEMO } from '@/api/config';
import { sendPlan } from '@/api/plan';
import { uploadVoice } from '@/api/voice';
import { ClarifyBubble } from '@/components/ClarifyBubble';
import { ConstraintChips } from '@/components/ConstraintChips';
import { DemoSamples } from '@/components/DemoSamples';
import { EmptyOrErrorState } from '@/components/EmptyOrErrorState';
import { errorText } from '@/components/errorText';
import { Hero } from '@/components/Hero';
import { LoadingStages } from '@/components/LoadingStages';
import { PermissionDialog } from '@/components/PermissionDialogs';
import { PlaceCard } from '@/components/PlaceCard';
import {
  AppText,
  Button,
  Card,
  Chip,
  Input,
  ListItem,
  Row,
  Screen,
  SegmentedTabs,
  SwitchRow,
} from '@/components/ui';
import { VoiceButton } from '@/components/VoiceButton';
import { VoiceUnavailable } from '@/components/VoiceUnavailable';
import { WeightsSheet } from '@/components/WeightsSheet';
import { useBookings } from '@/hooks/useBookings';
import { useConfig } from '@/hooks/useConfig';
import { useMyLocation } from '@/hooks/useMyLocation';
import { useOnline } from '@/hooks/useOnline';
import { usePermission } from '@/hooks/usePermission';
import { CITY_EXAMPLES } from '@/i18n/content';
import { openClarification, usePlan, type PickTarget } from '@/store/plan';
import { usePrefs } from '@/store/prefs';
import { useTrips } from '@/store/trips';
import { size, spacing, useTheme } from '@/theme';
import type { FinalResponse, InputType, OrchestratorInput, PlaceValue } from '@/types';
import { CITY_STARTS, cityOf, detectCity, FALLBACK_CITIES } from '@/utils/geo';
import { effectiveWeights, nightActive } from '@/utils/night';
import type { PermissionKind } from '@/utils/permissions';
import { discardRecording, type Recording } from '@/utils/recording';
import { buildPlanRequest } from '@/utils/request';
import { isNight } from '@/utils/sun';
import { atClock, nowIso } from '@/utils/time';
import { unratedTrip } from '@/utils/trip';
import { matchingPreset } from '@/utils/weights';

type Outgoing = { request: OrchestratorInput } | { clip: Recording };

// Why a typed or spoken request came back as a question.
const PARSE_WARNINGS = ['asr_unavailable', 'asr_low_confidence', 'llm_parse_failed'] as const;

export default function PlanScreen() {
  const { t } = useTranslation();
  const { colors } = useTheme();
  const plan = usePlan();
  const prefs = usePrefs();
  const config = useConfig();
  const online = useOnline();
  const location = useMyLocation();
  const locationPermission = usePermission('location');
  const microphone = usePermission('microphone');
  const [asking, setAsking] = useState<PermissionKind | null>(null);
  const [weightsOpen, setWeightsOpen] = useState(false);
  const [problem, setProblem] = useState<'needText' | 'needDestination' | null>(null);

  const rides = useBookings();
  const feedback = useTrips((s) => s.feedback);
  const unrated = unratedTrip(rides.bookings, feedback, nowIso(WEB_DEMO));
  const hasTickets = Object.keys(rides.tickets).length > 0;

  const clarification = openClarification(plan);
  const cities = config.data?.cities ?? FALLBACK_CITIES;
  // The chosen start decides the city, else the phone's position, else the destination.
  const city = detectCity([plan.origin, location.point, plan.destination], cities);
  const cityStart = CITY_STARTS[city];
  const userPoint = plan.origin ?? location.point ?? cityStart;
  const startCity = cityOf(userPoint, cities);
  const endCity = plan.destination ? cityOf(plan.destination, cities) : null;
  const outside = startCity === null || (plan.destination !== null && endCity === null);
  const maxWalkM = plan.chips.maxWalkM === undefined ? prefs.maxWalkM : plan.chips.maxWalkM;
  const chips = { ...plan.chips, maxWalkM };

  const voiceEnabled = config.data?.voice_enabled === true;
  const micBlocked = !WEB_DEMO && microphone.state === 'denied';
  // Without the microphone the Voice tab is locked (Frontend Guide §8); with the voice service down it opens
  // and says so.
  const mode: InputType = plan.inputType === 'voice' && micBlocked ? 'text' : plan.inputType;

  // Trips stay within one city. Only the form sends the chosen destination, so only it is stopped here.
  const crossCity = mode === 'form' && !outside && endCity !== null && endCity !== startCity;

  /** "My location" as a place: the phone's position, else the city's fallback point. */
  const myPlace: PlaceValue = location.point
    ? { name: t('plan.myLocation'), ...location.point }
    : cityStart;

  /** The request for the current inputs. An open question keeps its request_id. */
  const build = (inputType: InputType, extra: { text?: string; audioUrl?: string } = {}) => {
    const s = usePlan.getState();
    return buildPlanRequest({
      inputType,
      language: prefs.language,
      now: nowIso(s.demoTime),
      userLocation: userPoint,
      sliderWeights: s.sliderWeights,
      nightOverride: s.nightOverride,
      requestId: openClarification(s)?.request_id,
      origin: s.origin ?? myPlace,
      destination: s.destination ?? undefined,
      chips,
      ...extra,
    });
  };

  const handle = (response: FinalResponse) => {
    usePlan.getState().answered(response);
    if (response.status === 'ok') {
      usePlan.getState().setText('');
      router.push('/results');
    } else if (response.status === 'clarify' && usePlan.getState().inputType === 'form') {
      usePlan.getState().setInputType('text');
    }
  };

  const submit = useMutation({
    mutationFn: async (out: Outgoing) => {
      let request: OrchestratorInput;
      if ('clip' in out) {
        const uploaded = await uploadVoice(out.clip);
        // The server keeps the upload for 24 hours; the phone needs no copy of the recording.
        discardRecording(out.clip);
        request = build('voice', { audioUrl: uploaded.audio_url });
      } else {
        request = out.request;
      }
      usePlan.getState().sent(request);
      return sendPlan(request);
    },
    networkMode: 'always',
    onSuccess: handle,
  });

  const send = (inputType: 'text' | 'form', text?: string) => {
    const s = usePlan.getState();
    if (inputType === 'text' && !text?.trim()) return setProblem('needText');
    if (inputType === 'form' && !s.destination) return setProblem('needDestination');
    setProblem(null);
    submit.mutate({ request: build(inputType, { text }) });
  };

  /** Same request_id, fresh clock; a recording that never got uploaded is uploaded again. */
  const retry = () => {
    const current = usePlan.getState().currentRequest;
    const last = submit.variables;
    if (last && 'clip' in last && submit.isError && current === null) return submit.mutate(last);
    if (!current) return submit.reset();
    submit.mutate({ request: { ...current, now: nowIso(usePlan.getState().demoTime) } });
  };

  const switchToSliders = () => {
    submit.reset();
    usePlan.getState().dismissClarify();
    if (usePlan.getState().lastResponse?.status === 'error') usePlan.setState({ lastResponse: null });
    usePlan.getState().setInputType('form');
    setWeightsOpen(true);
  };

  const chooseTab = (tab: InputType) => {
    setProblem(null);
    plan.setInputType(tab);
    if (tab !== 'voice') return;
    // The language service may have come or gone since the app started.
    void config.refetch();
    // Not asked for when voice is known to be off.
    if (!WEB_DEMO && config.data?.voice_enabled !== false && microphone.state === 'undetermined') setAsking('microphone');
  };

  /** The corrected words of a recording: a new text request, not an answer to the old question. */
  const sendCorrected = (text: string) => {
    submit.reset();
    usePlan.getState().dismissClarify();
    usePlan.getState().setInputType('text');
    usePlan.getState().setText(text);
    send('text', text);
  };

  const choose = (target: PickTarget) => router.push({ pathname: '/places', params: { target } });

  const failed = submit.isError || (!submit.isPending && submit.data?.status === 'error');
  const failureText = submit.isError
    ? errorText(submit.error, t, prefs.language)
    : submit.data?.explanation_text || t('errors.server');

  // The backend judges night by the departure time of a form, else by now.
  const now = nowIso(plan.demoTime);
  const leaving = mode === 'form' && chips.departAt ? atClock(now, chips.departAt, true) : now;
  const afterSunset = isNight(leaving, userPoint.lat, userPoint.lon);
  const night = nightActive(plan.nightOverride, prefs.nightMode, leaving, userPoint);
  const { weights, source } = effectiveWeights({
    sliders: plan.sliderWeights,
    night,
    nightWeights: config.data?.night_weights,
    saved: prefs.weights,
  });
  const preset = matchingPreset(weights, config.data?.slider_presets);
  const weightsLabel =
    source === 'sliders'
      ? t('weights.buttonSet', { name: preset ? t(`weights.presets.${preset}`) : t('weights.custom') })
      : source === 'night'
        ? t('weights.buttonSet', { name: t('night.weights') })
        : t('weights.button');
  const sendDisabled = !online || outside || crossCity || submit.isPending;

  return (
    <Screen
      testID="plan"
      hero={<Hero title={t('plan.hero')} subtitle={t('plan.heroSubtitle')} />}
      footer={
        mode !== 'voice' && !(mode === 'text' && clarification) && !failed ? (
          <>
            {problem ? (
              <AppText color={colors.danger} center accessibilityLiveRegion="polite" testID="plan-problem">
                {t(`plan.${problem}`)}
              </AppText>
            ) : null}
            <Button
              testID="plan-send"
              label={t('plan.send')}
              icon="magnify"
              variant="cta"
              busy={submit.isPending}
              disabled={sendDisabled}
              onPress={() => send(mode === 'form' ? 'form' : 'text', plan.text)}
            />
          </>
        ) : null
      }
    >
      {/* The card sits on the lower edge of the hero. */}
      <View style={{ marginTop: -(size.heroOverlap + spacing.lg) }}>
        <PlaceCard
          from={plan.origin?.name ?? t('plan.myLocation')}
          to={plan.destination?.name ?? t('plan.chooseDestination')}
          onFrom={() => choose('origin')}
          onTo={() => choose('destination')}
          onSwap={() => plan.swapPlaces(myPlace)}
          canSwap={plan.origin !== null || plan.destination !== null}
        >
          {plan.origin === null && location.point === null ? (
            <Row>
              <AppText variant="small" muted testID="location-fallback" style={{ flexShrink: 1 }}>
                {location.checking
                  ? t('plan.locationChecking')
                  : t('plan.locationFallback', { place: cityStart.name })}
              </AppText>
              {!WEB_DEMO && locationPermission.state === 'undetermined' ? (
                <Chip label={t('common.allow')} icon="map-marker-outline" onPress={() => setAsking('location')} />
              ) : null}
            </Row>
          ) : null}
        </PlaceCard>
      </View>

      {!online ? (
        <EmptyOrErrorState
          testID="offline"
          icon="cloud-off-outline"
          title={t('errors.offline')}
          message={t('plan.offline')}
          actions={[
            ...(plan.lastResults
              ? [
                  {
                    label: t('plan.lastResults'),
                    variant: 'secondary' as const,
                    onPress: () => router.push('/results'),
                    testID: 'offline-results',
                  },
                ]
              : []),
            ...(hasTickets
              ? [
                  {
                    label: t('plan.savedTickets'),
                    variant: 'secondary' as const,
                    onPress: () => router.push('/trips'),
                    testID: 'offline-tickets',
                  },
                ]
              : []),
          ]}
        />
      ) : null}

      {unrated ? (
        <Card testID="rate-banner">
          <ListItem icon="star-outline" title={t('plan.rate')} />
          <Button
            testID="rate-action"
            label={t('plan.rateAction')}
            variant="secondary"
            onPress={() => router.push(`/feedback/${unrated.booking_id}`, { withAnchor: true })}
          />
        </Card>
      ) : null}

      {outside ? (
        <EmptyOrErrorState testID="outside" icon="map-marker-outline" title={t('errors.outsideArea')} />
      ) : null}
      {crossCity ? (
        <EmptyOrErrorState testID="cross-city" icon="map-marker-outline" title={t('errors.crossCity')} />
      ) : null}

      <SegmentedTabs<InputType>
        value={mode}
        onChange={chooseTab}
        options={[
          { value: 'text', label: t('plan.tabs.text'), icon: 'chat-outline' },
          { value: 'voice', label: t('plan.tabs.voice'), icon: 'microphone-outline', disabled: micBlocked },
          { value: 'form', label: t('plan.tabs.form'), icon: 'format-list-bulleted' },
        ]}
      />
      {micBlocked ? (
        <View testID="mic-denied" style={{ gap: spacing.xs }}>
          <AppText variant="small" muted>
            {t('voice.denied')}
          </AppText>
          {microphone.openSettings ? (
            <Button label={t('common.openSettings')} variant="ghost" onPress={microphone.openSettings} />
          ) : null}
        </View>
      ) : null}

      {submit.isPending ? <LoadingStages /> : null}

      {failed && !submit.isPending ? (
        <EmptyOrErrorState
          testID="plan-error"
          illustration="offline"
          title={t('errors.title')}
          message={failureText}
          actions={[
            { label: t('common.retry'), onPress: retry, variant: 'cta', testID: 'plan-retry', disabled: !online },
            {
              label: t('errors.useSliders'),
              variant: 'secondary',
              onPress: switchToSliders,
              testID: 'plan-sliders',
            },
          ]}
        />
      ) : null}

      {!submit.isPending && !failed ? (
        <>
          {clarification && mode !== 'form' ? (
            <ClarifyBubble
              question={clarification.clarification_question ?? ''}
              audioUrl={clarification.audio_url}
              transcript={clarification.transcript}
              onCorrect={sendCorrected}
              disabled={!online || outside}
              onReply={(answer) => send('text', answer)}
              onUseForm={() => plan.setInputType('form')}
              onStartOver={() => {
                plan.dismissClarify();
                submit.reset();
              }}
            />
          ) : null}
          {PARSE_WARNINGS.filter((code) => clarification?.warnings?.includes(code)).map((code) => (
            <AppText key={code} variant="small" muted testID="parse-failed">
              {t(`warnings.${code}`)}
            </AppText>
          ))}

          {mode === 'text' && !clarification ? (
            <>
              <Input
                testID="chat-input"
                label={t('plan.tabs.text')}
                placeholder={t('plan.chatPlaceholder')}
                value={plan.text}
                onChangeText={(text) => {
                  plan.setText(text);
                  setProblem(null);
                }}
                multiline
                numberOfLines={3}
                style={{ minHeight: size.mic }}
              />
              {WEB_DEMO ? (
                <DemoSamples onPick={() => setProblem(null)} />
              ) : (
                <View style={{ gap: spacing.sm }}>
                  <AppText variant="small" weight="semibold">
                    {t('plan.examples')}
                  </AppText>
                  {CITY_EXAMPLES[city].map((example) => (
                    <Chip
                      key={example.language}
                      testID={`example-${example.language}`}
                      block
                      icon="message-text-outline"
                      selected={plan.text === example.text}
                      label={example.text}
                      onPress={() => {
                        plan.setText(example.text);
                        setProblem(null);
                      }}
                    />
                  ))}
                </View>
              )}
            </>
          ) : null}

          {mode === 'voice' ? (
            WEB_DEMO || (config.data && !voiceEnabled) ? (
              <VoiceUnavailable
                checking={config.isFetching}
                onUse={chooseTab}
                onCheck={() => void config.refetch()}
              />
            ) : (
              <VoiceButton
                disabled={!online || outside}
                onClip={(clip) => {
                  usePlan.setState({ currentRequest: null });
                  submit.mutate({ clip });
                }}
              />
            )
          ) : null}
        </>
      ) : null}

      <View style={{ gap: spacing.sm }}>
        <ConstraintChips
          values={chips}
          onChange={plan.setChips}
          keys={mode === 'form' ? ['departAt', 'arriveBy', 'maxCostInr', 'maxWalkM'] : undefined}
        />
        {mode !== 'form' ? (
          <AppText variant="small" muted>
            {t('plan.chatChipsHint')}
          </AppText>
        ) : null}
      </View>

      <Card>
        <ListItem
          testID="weights-button"
          icon="tune-variant"
          title={weightsLabel}
          onPress={() => setWeightsOpen(true)}
        />
        {afterSunset || prefs.nightMode === 'on' || plan.nightOverride !== null ? (
          <SwitchRow
            testID="night-toggle"
            icon="weather-night"
            label={t('night.toggle')}
            value={night}
            onChange={plan.setNightOverride}
          />
        ) : null}
        {source === 'night' ? (
          <AppText variant="small" muted testID="night-hint">
            {t('night.hint')}
          </AppText>
        ) : null}
      </Card>

      {!WEB_DEMO && config.data?.demo_mode ? (
        <View style={{ gap: spacing.xs }}>
          <AppText variant="caption" muted>
            {USE_MOCKS ? `${t('plan.developer')} · ${t('profile.mock')}` : t('plan.developer')}
          </AppText>
          <Card>
            <SwitchRow
              testID="demo-time"
              icon="code-tags"
              label={t('plan.demoTime')}
              value={plan.demoTime}
              onChange={plan.setDemoTime}
            />
          </Card>
        </View>
      ) : null}

      <WeightsSheet
        visible={weightsOpen}
        onClose={() => setWeightsOpen(false)}
        value={weights}
        presets={config.data?.slider_presets}
        onChange={plan.setSliderWeights}
        onUseSaved={() => plan.setSliderWeights(null)}
      />
      <PermissionDialog
        kind={asking ?? 'location'}
        visible={asking !== null}
        onClose={() => setAsking(null)}
        onAllow={() => {
          const kind = asking;
          setAsking(null);
          if (kind === 'location') void locationPermission.request();
          if (kind === 'microphone') void microphone.request();
        }}
      />
    </Screen>
  );
}
