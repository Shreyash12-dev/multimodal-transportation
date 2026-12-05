// S12 Ticket. Saved on the phone the first time it is seen, so it opens without internet.
import { router, useLocalSearchParams } from 'expo-router';
import { useTranslation } from 'react-i18next';

import { WEB_DEMO } from '@/api/config';
import { EmptyOrErrorState } from '@/components/EmptyOrErrorState';
import { errorText } from '@/components/errorText';
import { ModeStrip } from '@/components/ModeStrip';
import { QrTicket } from '@/components/QrTicket';
import { AppText, Button, Card, Header, Screen, SkeletonList, Tag } from '@/components/ui';
import { useBooking } from '@/hooks/useBookings';
import { useClock } from '@/hooks/useClock';
import { usePrefs } from '@/store/prefs';
import { useTrips } from '@/store/trips';
import { nowIso } from '@/utils/time';
import { needsFeedback, phaseOf } from '@/utils/trip';

export default function Ticket() {
  const { t } = useTranslation();
  const { bookingId } = useLocalSearchParams<{ bookingId: string }>();
  const lang = usePrefs((s) => s.language);
  const { booking, saved, gone, loading, error, online, refetch } = useBooking(bookingId);
  const mark = useTrips((s) => s.feedback[bookingId]);
  useClock();
  // A ticket's validity is judged by the real clock, as the backend judges it.
  const now = nowIso(WEB_DEMO);

  const toTrips = () => router.dismissTo('/trips');
  const back = () => (router.canGoBack() ? router.back() : router.replace('/trips'));
  const header = <Header title={t('ticket.title')} onBack={back} />;

  if (!booking) {
    return (
      <Screen testID="ticket" header={header}>
        {loading ? (
          <SkeletonList rows={4} testID="ticket-loading" />
        ) : (
          <EmptyOrErrorState
            testID="ticket-missing"
            illustration="trips"
            title={t('ticket.notFound')}
            message={gone ? undefined : online && error ? errorText(error, t, lang) : t('ticket.notSaved')}
            actions={[
              ...(gone ? [] : [{ label: t('common.retry'), onPress: () => void refetch(), disabled: !online }]),
              { label: t('ticket.allTrips'), onPress: toTrips, variant: 'secondary' as const },
            ]}
          />
        )}
      </Screen>
    );
  }

  const phase = phaseOf(booking, now);
  const toRate = needsFeedback(booking, mark, now);

  return (
    <Screen
      testID="ticket"
      header={header}
      footer={
        <Button
          testID="ticket-open-trip"
          label={t('ticket.openTrip')}
          icon="map-marker-path"
          variant="cta"
          onPress={() => router.push(`/trip/${booking.booking_id}`)}
        />
      }
    >
      {!online ? (
        <EmptyOrErrorState testID="offline" icon="cloud-off-outline" title={t('errors.offline')} />
      ) : null}
      <QrTicket booking={booking} expired={phase === 'past'} />
      {saved ? (
        <Tag testID="ticket-saved" icon="cellphone-check" label={t('ticket.saved')} />
      ) : null}
      {booking.journey ? (
        <Card>
          <AppText variant="heading">{t('booking.summary')}</AppText>
          {saved?.destinationName ? (
            <AppText variant="small" muted>
              {t('results.to', { place: saved.destinationName })}
            </AppText>
          ) : null}
          <ModeStrip legs={booking.journey.legs} />
        </Card>
      ) : null}
      {toRate ? (
        <Button
          testID="ticket-rate"
          label={t('trips.rate')}
          icon="star-outline"
          variant="secondary"
          onPress={() => router.push(`/feedback/${booking.booking_id}`)}
        />
      ) : null}
      <Button testID="ticket-all-trips" label={t('ticket.allTrips')} variant="ghost" onPress={toTrips} />
    </Screen>
  );
}
