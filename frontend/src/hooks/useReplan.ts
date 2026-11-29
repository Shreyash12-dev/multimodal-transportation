// A new plan from the results on screen (language, priorities, refresh, budget, departure time). The old
// results stay until a new answer with routes arrives.
import { useMutation } from '@tanstack/react-query';
import { router } from 'expo-router';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { sendPlan } from '@/api/plan';
import { errorText } from '@/components/errorText';
import { usePlan } from '@/store/plan';
import { usePrefs } from '@/store/prefs';
import type { OrchestratorInput } from '@/types';
import { buildReplan, type ReplanChange } from '@/utils/replan';
import { nowIso } from '@/utils/time';

export function useReplan({ onResults }: { onResults?: () => void } = {}) {
  const { t } = useTranslation();
  const language = usePrefs((s) => s.language);
  const shown = usePlan((s) => s.lastResults?.request_id);
  /** The results a re-plan started from: its failure says nothing about newer ones. */
  const [from, setFrom] = useState<string>();

  const mutation = useMutation({
    mutationFn: async (request: OrchestratorInput) => {
      usePlan.getState().sent(request);
      return sendPlan(request);
    },
    networkMode: 'always',
    onSuccess: (response) => {
      usePlan.getState().answered(response);
      if (response.status === 'ok') onResults?.();
      if (response.status === 'clarify') {
        // The question is asked and answered on Plan.
        if (usePlan.getState().inputType === 'form') usePlan.getState().setInputType('text');
        router.dismissTo('/plan');
      }
    },
  });

  const send = (change: Omit<ReplanChange, 'now'>) => {
    const s = usePlan.getState();
    if (!s.lastResults || mutation.isPending) return;
    const request = buildReplan(
      {
        request: s.lastResultsRequest,
        response: s.lastResults,
        startName: t('plan.myLocation'),
        destinationName: t('results.destination'),
      },
      { ...change, now: nowIso(s.demoTime) },
    );
    if (!request) return;
    setFrom(s.lastResults.request_id);
    mutation.mutate(request);
  };

  /** The request that failed, with the same request_id and a fresh clock (Frontend Guide §8). */
  const retry = () => {
    const failed = mutation.variables;
    if (failed) mutation.mutate({ ...failed, now: nowIso(usePlan.getState().demoTime) });
  };

  const failure = mutation.isError
    ? errorText(mutation.error, t, language)
    : mutation.data?.status === 'error'
      ? mutation.data.explanation_text || t('errors.server')
      : null;

  return {
    send,
    retry,
    pending: mutation.isPending,
    failure: mutation.isPending || from !== shown ? null : failure,
  };
}
