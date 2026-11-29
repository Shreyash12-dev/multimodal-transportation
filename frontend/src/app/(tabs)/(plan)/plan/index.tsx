// S05: the hub. Chat, voice and form input; clarify, loading and error states.
import { useMutation, useQuery } from '@tanstack/react-query';
import { router } from 'expo-router';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Pressable, Switch, View } from 'react-native';

import { listBookings, unratedTrip } from '@/api/booking';
import { USE_MOCKS } from '@/api/config';
import { sendPlan } from '@/api/plan';
import { uploadVoice } from '@/api/voice';
import { ClarifyBubble } from '@/components/ClarifyBubble';
import { ConstraintChips } from '@/components/ConstraintChips';
import { EmptyOrErrorState } from '@/components/EmptyOrErrorState';
import { errorText } from '@/components/errorText';
import { LoadingStages } from '@/components/LoadingStages';
import { PermissionDialog } from '@/components/PermissionDialogs';
import { AppText, Button, Card, Chip, Field, Icon, Row, Screen, Segmented } from '@/components/ui';
import { VoiceButton } from '@/components/VoiceButton';
import { WeightsSheet } from '@/components/WeightsSheet';
import { useConfig } from '@/hooks/useConfig';
import { useMyLocation } from '@/hooks/useMyLocation';
import { useOnline } from '@/hooks/useOnline';
import { usePermission } from '@/hooks/usePermission';
import { EXAMPLE_PROMPTS } from '@/i18n/content';
import { openClarification, usePlan, type PickTarget } from '@/store/plan';
import { usePrefs } from '@/store/prefs';
import { radius, spacing, TOUCH, useTheme } from '@/theme';
import type { FinalResponse, InputType, OrchestratorInput, PlaceValue } from '@/types';
import { cityOf, FALLBACK_CITIES, FALLBACK_ORIGIN } from '@/utils/geo';
import type { PermissionKind } from '@/utils/permissions';
import type { Recording } from '@/utils/recording';
import { buildPlanRequest } from '@/utils/request';
import { isNight } from '@/utils/sun';
import { nowIso } from '@/utils/time';
import { matchingPreset } from '@/utils/weights';

type Outgoing = { request: OrchestratorInput } | { clip: Recording };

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

  const rides = useQuery({ queryKey: ['bookings', 'past'], queryFn: () => listBookings('past') });
  const unrated = rides.data ? unratedTrip(rides.data.bookings) : null;

  const clarification = openClarification(plan);
  const cities = config.data?.cities ?? FALLBACK_CITIES;
  const userPoint = plan.origin ?? location.point ?? FALLBACK_ORIGIN;
  const outside =
    cityOf(userPoint, cities) === null ||
    (plan.destination !== null && cityOf(plan.destination, cities) === null);
  const maxWalkM = plan.chips.maxWalkM === undefined ? prefs.maxWalkM : plan.chips.maxWalkM;
  const chips = { ...plan.chips, maxWalkM };

  const voiceEnabled = config.data?.voice_enabled === true;
  const micBlocked = microphone.state === 'denied';
  const voiceOff = !voiceEnabled || micBlocked;
  const mode: InputType = plan.inputType === 'voice' && voiceOff ? 'text' : plan.inputType;

  /** The request for the current inputs. An open question keeps its request_id. */
  const build = (inputType: InputType, extra: { text?: string; audioUrl?: string } = {}) => {
    const s = usePlan.getState();
    const myPlace: PlaceValue = location.point
      ? { name: t('plan.myLocation'), ...location.point }
      : FALLBACK_ORIGIN;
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

  const useSliders = () => {
    submit.reset();
    usePlan.getState().dismissClarify();
    if (usePlan.getState().lastResponse?.status === 'error') usePlan.setState({ lastResponse: null });
    usePlan.getState().setInputType('form');
    setWeightsOpen(true);
  };

  const chooseTab = (tab: InputType) => {
    setProblem(null);
    plan.setInputType(tab);
    if (tab === 'voice' && microphone.state === 'undetermined') setAsking('microphone');
  };

  const choose = (target: PickTarget) => router.push({ pathname: '/places', params: { target } });

  const failed = submit.isError || (!submit.isPending && submit.data?.status === 'error');
  const failureText = submit.isError
    ? errorText(submit.error, t, prefs.language)
    : (submit.data?.explanation_text || t('errors.server'));

  const nightNow = isNight(nowIso(plan.demoTime), userPoint.lat, userPoint.lon);
  const nightValue = plan.nightOverride ?? prefs.nightMode !== 'off';
  const weights = plan.sliderWeights ?? prefs.weights;
  const preset = matchingPreset(weights, config.data?.slider_presets);
  const weightsLabel = plan.sliderWeights
    ? t('weights.buttonSet', { name: preset ? t(`weights.presets.${preset}`) : t('weights.custom') })
    : t('weights.button');
  const sendDisabled = !online || outside || submit.isPending;

  return (
    <Screen
      testID="plan"
      edges={['left', 'right']}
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
              icon="search"
              busy={submit.isPending}
              disabled={sendDisabled}
              onPress={() => send(mode === 'form' ? 'form' : 'text', plan.text)}
            />
          </>
        ) : null
      }
    >
      {!online ? (
        <EmptyOrErrorState
          testID="offline"
          icon="cloud-offline"
          title={t('errors.offline')}
          message={t('plan.offline')}
          actions={
            plan.lastResults
              ? [{ label: t('plan.lastResults'), variant: 'secondary', onPress: () => router.push('/results') }]
              : []
          }
        />
      ) : null}

      {unrated ? (
        <Card testID="rate-banner">
          <Row style={{ justifyContent: 'space-between' }}>
            <Row style={{ flexShrink: 1 }}>
              <Icon name="star" color={colors.primary} />
              <AppText weight="semibold">{t('plan.rate')}</AppText>
            </Row>
            <Button label={t('plan.rateAction')} variant="secondary" onPress={() => router.push('/trips')} />
          </Row>
        </Card>
      ) : null}

      <Card>
        <PlaceRow
          testID="chip-origin"
          label={t('plan.from')}
          value={plan.origin?.name ?? t('plan.myLocation')}
          icon="locate"
          onPress={() => choose('origin')}
        />
        <PlaceRow
          testID="chip-destination"
          label={t('plan.to')}
          value={plan.destination?.name ?? t('plan.chooseDestination')}
          icon="flag"
          onPress={() => choose('destination')}
        />
        {plan.origin === null && location.point === null ? (
          <Row>
            <AppText variant="small" muted testID="location-fallback" style={{ flexShrink: 1 }}>
              {location.checking
                ? t('plan.locationChecking')
                : t('plan.locationFallback', { place: FALLBACK_ORIGIN.name })}
            </AppText>
            {locationPermission.state === 'undetermined' ? (
              <Chip label={t('common.allow')} icon="location" onPress={() => setAsking('location')} />
            ) : null}
          </Row>
        ) : null}
      </Card>

      {outside ? (
        <EmptyOrErrorState testID="outside" icon="map" title={t('errors.outsideArea')} />
      ) : null}

      <Segmented<InputType>
        value={mode}
        onChange={chooseTab}
        options={[
          { value: 'text', label: t('plan.tabs.text'), icon: 'chatbubble' },
          { value: 'voice', label: t('plan.tabs.voice'), icon: 'mic', disabled: voiceOff },
          { value: 'form', label: t('plan.tabs.form'), icon: 'list' },
        ]}
      />
      {micBlocked ? (
        <View testID="mic-denied" style={{ gap: spacing.xs }}>
          <AppText variant="small" muted>
            {t('voice.denied')}
          </AppText>
          {microphone.openSettings ? (
            <Button label={t('common.openSettings')} variant="text" onPress={microphone.openSettings} />
          ) : null}
        </View>
      ) : config.data && !voiceEnabled ? (
        <AppText variant="small" muted testID="voice-unavailable">
          {t('voice.unavailable')}
        </AppText>
      ) : null}

      {submit.isPending ? <LoadingStages /> : null}

      {failed && !submit.isPending ? (
        <EmptyOrErrorState
          testID="plan-error"
          title={t('errors.title')}
          message={failureText}
          actions={[
            { label: t('common.retry'), onPress: retry, testID: 'plan-retry', disabled: !online },
            { label: t('errors.useSliders'), variant: 'secondary', onPress: useSliders, testID: 'plan-sliders' },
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
              disabled={!online || outside}
              onReply={(answer) => send('text', answer)}
              onUseForm={() => plan.setInputType('form')}
              onStartOver={() => {
                plan.dismissClarify();
                submit.reset();
              }}
            />
          ) : null}
          {clarification?.warnings?.includes('llm_parse_failed') ? (
            <AppText variant="small" muted testID="parse-failed">
              {t('warnings.llm_parse_failed')}
            </AppText>
          ) : null}

          {mode === 'text' && !clarification ? (
            <>
              <Field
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
                style={{ minHeight: 96, textAlignVertical: 'top' }}
              />
              <AppText variant="small" weight="semibold">
                {t('plan.examples')}
              </AppText>
              {EXAMPLE_PROMPTS.map((example) => (
                <Pressable
                  key={example.language}
                  testID={`example-${example.language}`}
                  accessibilityRole="button"
                  onPress={() => {
                    plan.setText(example.text);
                    setProblem(null);
                  }}
                  style={{
                    minHeight: TOUCH,
                    justifyContent: 'center',
                    borderRadius: radius.md,
                    backgroundColor: colors.surfaceAlt,
                    padding: spacing.sm,
                  }}
                >
                  <AppText variant="small">{example.text}</AppText>
                </Pressable>
              ))}
            </>
          ) : null}

          {mode === 'voice' ? (
            <VoiceButton
              disabled={!online || outside}
              onClip={(clip) => {
                usePlan.setState({ currentRequest: null });
                submit.mutate({ clip });
              }}
            />
          ) : null}
        </>
      ) : null}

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

      <Button
        testID="weights-button"
        label={weightsLabel}
        icon="options"
        variant="secondary"
        onPress={() => setWeightsOpen(true)}
      />

      {nightNow || plan.nightOverride !== null ? (
        <SwitchRow
          testID="night-toggle"
          label={t('night.toggle')}
          value={nightValue}
          onChange={plan.setNightOverride}
        />
      ) : null}

      {config.data?.demo_mode ? (
        <View style={{ gap: spacing.xs }}>
          <AppText variant="small" muted>
            {USE_MOCKS ? `${t('plan.developer')} · ${t('profile.mock')}` : t('plan.developer')}
          </AppText>
          <SwitchRow
            testID="demo-time"
            label={t('plan.demoTime')}
            value={plan.demoTime}
            onChange={plan.setDemoTime}
          />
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

function PlaceRow({
  label,
  value,
  icon,
  onPress,
  testID,
}: {
  label: string;
  value: string;
  icon: 'locate' | 'flag';
  onPress: () => void;
  testID: string;
}) {
  const { colors } = useTheme();
  return (
    <Pressable
      testID={testID}
      onPress={onPress}
      accessibilityRole="button"
      accessibilityLabel={`${label}: ${value}`}
      style={({ pressed }) => ({
        minHeight: TOUCH + 8,
        flexDirection: 'row',
        alignItems: 'center',
        gap: spacing.sm,
        borderWidth: 1,
        borderColor: colors.border,
        borderRadius: radius.md,
        paddingHorizontal: spacing.md,
        opacity: pressed ? 0.7 : 1,
      })}
    >
      <Icon name={icon} color={colors.primary} />
      <View style={{ flex: 1 }}>
        <AppText variant="small" muted>
          {label}
        </AppText>
        <AppText weight="semibold" numberOfLines={2}>
          {value}
        </AppText>
      </View>
      <Icon name="chevron-forward" color={colors.textMuted} />
    </Pressable>
  );
}

function SwitchRow({
  label,
  value,
  onChange,
  testID,
}: {
  label: string;
  value: boolean;
  onChange: (value: boolean) => void;
  testID: string;
}) {
  const { colors } = useTheme();
  return (
    <Row style={{ justifyContent: 'space-between', flexWrap: 'nowrap', minHeight: TOUCH }}>
      <AppText style={{ flex: 1 }}>{label}</AppText>
      <Switch
        testID={testID}
        accessibilityLabel={label}
        value={value}
        onValueChange={onChange}
        trackColor={{ true: colors.primary, false: colors.border }}
      />
    </Row>
  );
}
