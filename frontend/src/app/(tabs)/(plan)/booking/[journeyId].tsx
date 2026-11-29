// Placeholder for S11 (Phase 14): booking review and demo payment.
import { router } from 'expo-router';
import { useTranslation } from 'react-i18next';

import { EmptyOrErrorState } from '@/components/EmptyOrErrorState';
import { Header, Screen, Tag } from '@/components/ui';

export default function Booking() {
  const { t } = useTranslation();
  const back = () => (router.canGoBack() ? router.back() : router.replace('/results'));
  return (
    <Screen testID="booking" header={<Header title={t('booking.title')} onBack={back} />}>
      <Tag icon="information-outline" label={t('booking.demo')} />
      <EmptyOrErrorState
        illustration="trips"
        title={t('booking.soon')}
        actions={[{ label: t('common.back'), onPress: back }]}
      />
    </Screen>
  );
}
