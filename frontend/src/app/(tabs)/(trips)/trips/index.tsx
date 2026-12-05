// S15 Trip history: upcoming and past bookings. Without internet the tickets saved on the phone are listed.
import { router } from 'expo-router';
import { useTranslation } from 'react-i18next';

import { WEB_DEMO } from '@/api/config';
import { EmptyOrErrorState } from '@/components/EmptyOrErrorState';
import { TripCard } from '@/components/TripCard';
import { AppText, Header, IconButton, Screen, SkeletonList } from '@/components/ui';
import { useBookings } from '@/hooks/useBookings';
import { useClock } from '@/hooks/useClock';
import { useTrips } from '@/store/trips';
import type { BookingResponse } from '@/types';
import { nowIso } from '@/utils/time';
import { needsFeedback, phaseOf, splitTrips } from '@/utils/trip';

export default function Trips() {
  const { t } = useTranslation();
  const { bookings, tickets, fromCache, loading, fetching, error, online, refetch } = useBookings();
  const marks = useTrips((s) => s.feedback);
  useClock();
  // Upcoming and past are judged by the real clock, as the backend judges them.
  const now = nowIso(WEB_DEMO);
  const { upcoming, past } = splitTrips(bookings, now);

  const header = (
    <Header
      title={t('trips.title')}
      action={
        <IconButton
          testID="trips-refresh"
          icon="refresh"
          label={t('trips.refresh')}
          variant="plain"
          disabled={!online || fetching}
          onPress={() => void refetch()}
        />
      }
    />
  );

  const card = (booking: BookingResponse) => {
    const id = booking.booking_id;
    return (
      <TripCard
        key={id}
        booking={booking}
        saved={tickets[id]}
        phase={phaseOf(booking, now)}
        toRate={needsFeedback(booking, marks[id], now)}
        onTicket={() => router.push(`/ticket/${id}`)}
        onTrip={() => router.push(`/trip/${id}`)}
        onRate={() => router.push(`/feedback/${id}`)}
      />
    );
  };

  return (
    <Screen testID="trips" header={header}>
      {!online ? (
        <EmptyOrErrorState testID="offline" icon="cloud-off-outline" title={t('trips.offline')} />
      ) : fromCache && error ? (
        <EmptyOrErrorState
          testID="trips-error"
          title={t('trips.failed')}
          actions={[{ label: t('common.retry'), onPress: () => void refetch(), testID: 'trips-retry' }]}
        />
      ) : null}

      {loading ? <SkeletonList rows={3} testID="trips-loading" /> : null}

      {!loading && bookings.length === 0 ? (
        <EmptyOrErrorState
          testID="trips-empty"
          illustration="trips"
          title={t('trips.emptyTitle')}
          message={t('trips.emptyBody')}
          actions={[{ label: t('trips.plan'), onPress: () => router.push('/plan'), variant: 'cta' }]}
        />
      ) : null}

      {bookings.length > 0 ? (
        <>
          <AppText variant="heading">{t('trips.upcoming')}</AppText>
          {upcoming.length > 0 ? (
            upcoming.map(card)
          ) : (
            <AppText muted testID="no-upcoming">
              {t('trips.noUpcoming')}
            </AppText>
          )}
          <AppText variant="heading">{t('trips.past')}</AppText>
          {past.length > 0 ? (
            past.map(card)
          ) : (
            <AppText muted testID="no-past">
              {t('trips.noPast')}
            </AppText>
          )}
        </>
      ) : null}
    </Screen>
  );
}
