// Placeholder for S15 (Phase 14).
import { useTranslation } from 'react-i18next';

import { EmptyOrErrorState } from '@/components/EmptyOrErrorState';
import { Header, Screen } from '@/components/ui';

export default function Trips() {
  const { t } = useTranslation();
  return (
    <Screen testID="trips" header={<Header title={t('trips.title')} />}>
      <EmptyOrErrorState illustration="trips" title={t('trips.emptyTitle')} message={t('trips.soon')} />
    </Screen>
  );
}
