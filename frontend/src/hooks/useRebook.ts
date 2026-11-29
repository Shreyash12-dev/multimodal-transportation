// "Find another route" (S13): plan again from where the user is now to where the booked trip ends, and show
// the new results. The booking itself is not changed.
import { useMutation } from '@tanstack/react-query';
import { router } from 'expo-router';
import { useTranslation } from 'react-i18next';

import { sendPlan } from '@/api/plan';
import { errorText } from '@/components/errorText';
import { showToast } from '@/components/ui';
import { usePlan } from '@/store/plan';
import { usePrefs } from '@/store/prefs';
import type { SavedTicket } from '@/store/trips';
import type { PlaceValue } from '@/types';
import { currentPoint } from '@/utils/location';
import { getPermission, requestPermission } from '@/utils/permissions';
import { buildRebook, tripDestination, tripPosition } from '@/utils/rebook';
import { nowIso } from '@/utils/time';

class CannotReplan extends Error {}

export function useRebook() {
  const { t } = useTranslation();
  const language = usePrefs((s) => s.language);

  const mutation = useMutation({
    mutationFn: async (trip: SavedTicket) => {
      const journey = trip.booking.journey;
      if (!journey) throw new CannotReplan();
      const now = nowIso(usePlan.getState().demoTime);
      if ((await getPermission('location')) === 'undetermined') await requestPermission('location');
      const point = await currentPoint();
      const from: PlaceValue | null = point
        ? { name: t('plan.myLocation'), ...point }
        : tripPosition(journey, now, trip.startName ?? t('results.start'));
      const to = tripDestination(journey, trip.destinationName ?? t('results.destination'));
      if (!from || !to) throw new CannotReplan();
      if (!point) showToast(t('trip.noLocation', { place: from.name }), 'map-marker-outline');
      const request = buildRebook({
        from,
        to,
        now,
        language,
        booked: trip.request,
        maxWalkM: usePrefs.getState().maxWalkM,
      });
      usePlan.getState().sent(request);
      return sendPlan(request);
    },
    networkMode: 'always',
    onSuccess: (response) => {
      usePlan.getState().answered(response);
      if (response.status === 'ok') router.push('/results', { withAnchor: true });
      else if (response.status === 'clarify') router.push('/plan');
    },
  });

  const failure =
    mutation.error instanceof CannotReplan
      ? t('trip.cannotReplan')
      : mutation.isError
        ? errorText(mutation.error, t, language)
        : mutation.data?.status === 'error'
          ? mutation.data.explanation_text || t('errors.server')
          : null;

  return { find: mutation.mutate, pending: mutation.isPending, failure };
}
