// S16 Profile and settings: language, saved priorities, walking limit, night mode, voice replies, units,
// notifications, About, Log out and Delete my data.
import { useMutation, useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { API_BASE_URL, USE_MOCKS } from '@/api/config';
import { deleteMyData, getPreferences } from '@/api/user';
import { AboutCard } from '@/components/AboutCard';
import { EmptyOrErrorState } from '@/components/EmptyOrErrorState';
import { errorText } from '@/components/errorText';
import { PushNotice } from '@/components/PushNotice';
import {
  AppText,
  BottomSheet,
  Button,
  Card,
  Header,
  ListItem,
  Screen,
  SegmentedTabs,
  showToast,
  SkeletonList,
  Stepper,
  SwitchRow,
  Tag,
} from '@/components/ui';
import { WeightsSheet } from '@/components/WeightsSheet';
import { useConfig } from '@/hooks/useConfig';
import { useOnline } from '@/hooks/useOnline';
import { useSavePreferences } from '@/hooks/useSavePreferences';
import { LANGUAGE_NAMES } from '@/i18n/content';
import { useDistance, usePrefs } from '@/store/prefs';
import { useSession } from '@/store/session';
import { eraseAfterDelete, signOut } from '@/store/signOut';
import type { Language, NightMode, Weights } from '@/types';
import type { DistanceUnits } from '@/utils/format';
import { matchingPreset, normaliseWeights } from '@/utils/weights';

const WALK_STEP_M = 100;
const WALK_MAX_M = 5000;
const LANGUAGES: Language[] = ['en', 'hi', 'mr'];
const NIGHT_MODES: NightMode[] = ['auto', 'on', 'off'];
const UNITS: DistanceUnits[] = ['metric', 'imperial'];

export default function Profile() {
  const { t } = useTranslation();
  const session = useSession((s) => s.session);
  const prefs = usePrefs();
  const distance = useDistance();
  const online = useOnline();
  const config = useConfig();
  const { save, retry, error: saveError } = useSavePreferences();
  const [draft, setDraft] = useState<Weights | null>(null);
  const [confirming, setConfirming] = useState(false);

  // The same query the tabs layout keeps in step: saving before it answered would overwrite the account.
  const saved = useQuery({
    queryKey: ['preferences', session?.userId],
    queryFn: getPreferences,
    enabled: session !== null,
  });
  const editable = saved.data !== undefined && online;

  const remove = useMutation({
    mutationFn: deleteMyData,
    networkMode: 'always',
    onSuccess: async () => {
      setConfirming(false);
      showToast(t('profile.deleted'), 'delete-outline');
      await eraseAfterDelete();
    },
  });

  const preset = matchingPreset(prefs.weights, config.data?.slider_presets);

  const chooseLanguage = (language: Language) => {
    if (language === prefs.language) return;
    prefs.setLanguage(language);
    if (editable) save();
  };

  return (
    <Screen testID="profile" header={<Header title={t('profile.title')} />}>
      {session?.demo ? <Tag label={t('profile.demoAccount')} icon="cellphone-message" /> : null}
      {!online ? (
        <EmptyOrErrorState testID="offline" icon="cloud-off-outline" title={t('profile.offline')} />
      ) : null}
      {saveError ? (
        <EmptyOrErrorState
          testID="save-error"
          title={t('profile.saveFailed')}
          message={errorText(saveError, t, prefs.language)}
          actions={[{ label: t('common.retry'), onPress: () => retry(), disabled: !online }]}
        />
      ) : null}

      <Card testID="language-card">
        <AppText variant="heading">{t('profile.language')}</AppText>
        <SegmentedTabs<Language>
          value={prefs.language}
          onChange={chooseLanguage}
          options={LANGUAGES.map((value) => ({ value, label: LANGUAGE_NAMES[value] }))}
        />
      </Card>

      {saved.data === undefined && saved.isError ? (
        <EmptyOrErrorState
          testID="prefs-error"
          title={t('profile.loadFailed')}
          message={errorText(saved.error, t, prefs.language)}
          actions={[{ label: t('common.retry'), onPress: () => void saved.refetch() }]}
        />
      ) : saved.data === undefined && online ? (
        <SkeletonList rows={3} testID="prefs-loading" />
      ) : null}

      {saved.data !== undefined ? (
        <Card testID="travel-settings">
          <AppText variant="heading">{t('profile.travel')}</AppText>
          <ListItem
            testID="saved-weights"
            icon="tune-variant"
            title={t('profile.priorities')}
            subtitle={preset ? t(`weights.presets.${preset}`) : t('weights.custom')}
            onPress={editable ? () => setDraft(prefs.weights) : undefined}
          />
          <Stepper
            label={t('setup.maxWalk')}
            valueText={distance(prefs.maxWalkM)}
            disabled={!editable}
            onMinus={() => save({ maxWalkM: Math.max(0, usePrefs.getState().maxWalkM - WALK_STEP_M) })}
            onPlus={() => save({ maxWalkM: Math.min(WALK_MAX_M, usePrefs.getState().maxWalkM + WALK_STEP_M) })}
          />
          <AppText weight="medium">{t('setup.night')}</AppText>
          <SegmentedTabs<NightMode>
            value={prefs.nightMode}
            onChange={(nightMode) => save({ nightMode })}
            options={NIGHT_MODES.map((value) => ({ value, label: t(`night.${value}`), disabled: !editable }))}
          />
          <SwitchRow
            testID="voice-replies"
            icon="account-voice"
            label={t('profile.voiceReplies')}
            value={prefs.voiceReplies}
            disabled={!editable}
            onChange={(voiceReplies) => save({ voiceReplies })}
          />
          <AppText variant="small" muted>
            {t('profile.voiceHint')}
          </AppText>
        </Card>
      ) : null}

      <Card testID="units-card">
        <AppText variant="heading">{t('profile.units')}</AppText>
        <SegmentedTabs<DistanceUnits>
          value={prefs.units}
          onChange={prefs.setUnits}
          options={UNITS.map((value) => ({
            value,
            label: t(value === 'metric' ? 'profile.unitsMetric' : 'profile.unitsImperial'),
          }))}
        />
      </Card>

      <AppText variant="heading">{t('profile.notifications')}</AppText>
      <PushNotice />

      <AboutCard />

      <AppText variant="small" muted testID="server-url">
        {USE_MOCKS ? t('profile.mock') : t('profile.server', { url: API_BASE_URL })}
      </AppText>
      <Button
        label={t('profile.logout')}
        icon="logout"
        variant="secondary"
        onPress={() => void signOut()}
        testID="logout"
      />
      <Button
        testID="delete-data"
        label={t('profile.delete')}
        icon="delete-outline"
        variant="danger"
        onPress={() => {
          remove.reset();
          setConfirming(true);
        }}
      />

      <WeightsSheet
        visible={draft !== null}
        value={draft ?? prefs.weights}
        presets={config.data?.slider_presets}
        onChange={setDraft}
        onClose={() => setDraft(null)}
        onDone={() => {
          if (draft) save({ weights: normaliseWeights(draft) });
          setDraft(null);
        }}
        doneLabel={t('profile.savePriorities')}
      />

      <BottomSheet
        visible={confirming}
        title={t('profile.deleteTitle')}
        onClose={() => setConfirming(false)}
        testID="delete-dialog"
      >
        <AppText>{t('profile.deleteBody')}</AppText>
        <AppText variant="small" muted>
          {t('profile.deleteAnonymous')}
        </AppText>
        {!online ? <AppText testID="delete-offline">{t('profile.deleteOffline')}</AppText> : null}
        {remove.isError ? (
          <EmptyOrErrorState
            testID="delete-error"
            title={t('profile.deleteFailed')}
            message={errorText(remove.error, t, prefs.language)}
          />
        ) : null}
        <Button
          testID="delete-confirm"
          label={t('profile.deleteConfirm')}
          icon="delete-outline"
          variant="danger"
          busy={remove.isPending}
          disabled={!online}
          onPress={() => remove.mutate()}
        />
        <Button
          testID="delete-cancel"
          label={t('common.cancel')}
          variant="secondary"
          disabled={remove.isPending}
          onPress={() => setConfirming(false)}
        />
      </BottomSheet>
    </Screen>
  );
}
