// Placeholder for S15 (Phase 14).
import { useTranslation } from 'react-i18next';

import { EmptyOrErrorState } from '@/components/EmptyOrErrorState';
import { AppText, Screen } from '@/components/ui';

export default function Trips() {
  const { t } = useTranslation();
  return (
    <Screen testID="trips" edges={['top', 'left', 'right']}>
      <AppText variant="title">{t('trips.title')}</AppText>
      <EmptyOrErrorState icon="ticket" title={t('trips.soon')} />
    </Screen>
  );
}
