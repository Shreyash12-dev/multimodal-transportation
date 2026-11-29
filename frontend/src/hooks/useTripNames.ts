// What to call the start and destination of the results on screen, in the user's language.
import { useTranslation } from 'react-i18next';

import { resources } from '@/i18n';
import { usePlan } from '@/store/plan';

// A form may carry "My location" written in the language of the moment it was sent.
const MY_LOCATION: string[] = Object.values(resources).map((r) => r.translation.plan.myLocation);

export function useTripNames(): { startName: string; destinationName: string } {
  const { t } = useTranslation();
  const form = usePlan((s) => s.lastResultsRequest?.form);
  const origin = form?.origin.name;
  return {
    startName: origin && !MY_LOCATION.includes(origin) ? origin : t('plan.myLocation'),
    destinationName: form?.destination.name || t('results.destination'),
  };
}
