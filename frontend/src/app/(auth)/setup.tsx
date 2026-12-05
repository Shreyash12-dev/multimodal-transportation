// S04: priorities, walking limit, night mode and permissions, saved with PUT /v1/me/preferences.
import { useMutation, useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { View } from 'react-native';

import { WEB_DEMO } from '@/api/config';
import { getPreferences, putPreferences } from '@/api/user';
import { EmptyOrErrorState } from '@/components/EmptyOrErrorState';
import { errorText } from '@/components/errorText';
import { FullVersionCard } from '@/components/FullVersionCard';
import { PermissionRow } from '@/components/PermissionDialogs';
import { AppText, Button, Card, Screen, SegmentedTabs, showToast, SkeletonList, Stepper } from '@/components/ui';
import { WeightsEditor } from '@/components/WeightsSheet';
import { useConfig } from '@/hooks/useConfig';
import { useDistance, usePrefs } from '@/store/prefs';
import { useSession } from '@/store/session';
import { spacing } from '@/theme';
import type { NightMode, Preferences } from '@/types';

const WALK_STEP_M = 100;
const WALK_MAX_M = 5000;
const NIGHT_MODES: NightMode[] = ['auto', 'on', 'off'];

function Intro() {
  const { t } = useTranslation();
  return (
    <View style={{ gap: spacing.xs }}>
      <AppText variant="title">{t('setup.title')}</AppText>
      <AppText muted>{t('setup.subtitle')}</AppText>
    </View>
  );
}

export default function Setup() {
  const { t } = useTranslation();
  const language = usePrefs((s) => s.language);
  const userId = useSession((s) => s.session?.userId);
  const config = useConfig();
  const saved = useQuery({
    queryKey: ['preferences', userId],
    queryFn: getPreferences,
    enabled: userId !== undefined,
    networkMode: 'always',
  });

  if (saved.data) return <SetupForm saved={saved.data} presets={config.data?.slider_presets} />;
  return (
    <Screen testID="setup" edges={['top', 'bottom', 'left', 'right']}>
      <Intro />
      {saved.isError ? (
        // Saving without the stored values would overwrite them, so the form waits for them.
        <EmptyOrErrorState
          title={t('setup.loadFailed')}
          message={errorText(saved.error, t, language)}
          actions={[
            { label: t('common.retry'), onPress: () => void saved.refetch(), testID: 'setup-retry' },
            {
              label: t('common.notNow'),
              variant: 'ghost',
              onPress: () => userId && usePrefs.getState().finishSetup(userId),
              testID: 'setup-later',
            },
          ]}
        />
      ) : (
        <>
          <SkeletonList rows={4} testID="setup-loading" />
          <SkeletonList rows={2} />
        </>
      )}
    </Screen>
  );
}

function SetupForm({
  saved,
  presets,
}: {
  saved: Preferences;
  presets?: Record<string, Preferences['weights']> | null;
}) {
  const { t } = useTranslation();
  const language = usePrefs((s) => s.language);
  const userId = useSession((s) => s.session?.userId);
  const distance = useDistance();
  const [weights, setWeights] = useState(saved.weights);
  const [maxWalk, setMaxWalk] = useState(saved.max_walk_m ?? 800);
  const [night, setNight] = useState<NightMode>(saved.night_mode ?? 'auto');

  const finish = () => userId && usePrefs.getState().finishSetup(userId);

  const save = useMutation({
    // saved_places is left out on purpose: omitted = the backend keeps home / college / work.
    mutationFn: () =>
      putPreferences({
        weights,
        max_walk_m: maxWalk,
        language,
        night_mode: night,
        voice_replies: saved.voice_replies ?? false,
      }),
    networkMode: 'always',
    onSuccess: (result) => {
      usePrefs.getState().applyServer(result);
      showToast(t('setup.saved'));
      finish();
    },
  });

  return (
    <Screen
      testID="setup"
      edges={['top', 'bottom', 'left', 'right']}
      footer={
        <Button
          label={t('setup.save')}
          variant="cta"
          onPress={() => save.mutate()}
          busy={save.isPending}
          testID="setup-save"
        />
      }
    >
      <Intro />
      {save.isError ? (
        <EmptyOrErrorState
          title={t('setup.saveFailed')}
          message={errorText(save.error, t, language)}
          actions={[{ label: t('common.notNow'), variant: 'ghost', onPress: () => void finish() }]}
        />
      ) : null}
      <Card>
        <AppText variant="heading">{t('setup.priorities')}</AppText>
        <WeightsEditor value={weights} onChange={setWeights} presets={presets} />
      </Card>
      <Card>
        <Stepper
          label={t('setup.maxWalk')}
          valueText={distance(maxWalk)}
          onMinus={() => setMaxWalk((v) => Math.max(0, v - WALK_STEP_M))}
          onPlus={() => setMaxWalk((v) => Math.min(WALK_MAX_M, v + WALK_STEP_M))}
        />
      </Card>
      <Card>
        <AppText variant="heading">{t('setup.night')}</AppText>
        <SegmentedTabs
          value={night}
          onChange={setNight}
          options={NIGHT_MODES.map((mode) => ({ value: mode, label: t(`night.${mode}`) }))}
        />
      </Card>
      <AppText variant="heading">{t('setup.permissions')}</AppText>
      {WEB_DEMO ? (
        <FullVersionCard testID="setup-full" textKey="demo.permissions" />
      ) : (
        <>
          <PermissionRow kind="location" />
          <PermissionRow kind="microphone" />
          <PermissionRow kind="notifications" />
        </>
      )}
    </Screen>
  );
}
