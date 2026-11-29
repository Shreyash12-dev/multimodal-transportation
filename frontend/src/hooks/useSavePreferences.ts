// A settings change on S16: shown at once, then saved with PUT /v1/me/preferences. Quick repeats (the walk
// stepper) are sent once. saved_places is left out, so the backend keeps home / college / work.
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useCallback, useEffect, useRef } from 'react';
import { useTranslation } from 'react-i18next';

import { putPreferences } from '@/api/user';
import { showToast } from '@/components/ui';
import { usePrefs } from '@/store/prefs';
import { useSession } from '@/store/session';
import type { Preferences } from '@/types';

export const SAVE_DELAY_MS = 600;

export type PreferenceChange = Parameters<ReturnType<typeof usePrefs.getState>['edit']>[0];

function current(): Preferences {
  const p = usePrefs.getState();
  return {
    weights: p.weights,
    max_walk_m: p.maxWalkM,
    language: p.language,
    night_mode: p.nightMode,
    voice_replies: p.voiceReplies,
  };
}

export function useSavePreferences() {
  const { t } = useTranslation();
  const client = useQueryClient();
  const userId = useSession((s) => s.session?.userId);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const waiting = useRef<Preferences | null>(null);

  const mutation = useMutation({
    mutationFn: (body: Preferences) => putPreferences(body),
    networkMode: 'always',
    onSuccess: (saved) => {
      // A newer change is on its way: its answer will be the one to keep.
      if (waiting.current) return;
      client.setQueryData(['preferences', userId], saved);
      showToast(t('profile.saved'));
    },
  });
  const { mutate } = mutation;

  /** Apply the change on this phone and send everything shortly after. */
  const save = useCallback(
    (change: PreferenceChange = {}) => {
      usePrefs.getState().edit(change);
      waiting.current = current();
      if (timer.current) clearTimeout(timer.current);
      timer.current = setTimeout(() => {
        const body = waiting.current;
        waiting.current = null;
        if (body) mutate(body);
      }, SAVE_DELAY_MS);
    },
    [mutate],
  );

  // Leaving the screen does not lose the last change.
  useEffect(
    () => () => {
      if (timer.current) clearTimeout(timer.current);
      const body = waiting.current;
      waiting.current = null;
      if (body && useSession.getState().session) void putPreferences(body).catch(() => undefined);
    },
    [],
  );

  return {
    save,
    retry: () => mutation.variables && mutate(mutation.variables),
    error: mutation.error,
  };
}
