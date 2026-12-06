// S13 Active trip: where the trip is by the clock, and the delay alerts, checked every 30 seconds while the
// screen is open (a push says so when it is not).
import { useQuery } from '@tanstack/react-query';
import { router, useIsFocused, useLocalSearchParams } from 'expo-router';
import { useTranslation } from 'react-i18next';

import { getAlerts, markAlertRead } from '@/api/alerts';
import { WEB_DEMO } from '@/api/config';
import { AlertCard, REBOOK } from '@/components/AlertCard';
import { EmptyOrErrorState } from '@/components/EmptyOrErrorState';
import { errorText } from '@/components/errorText';
import { LegTimeline } from '@/components/LegTimeline';
import { PushNotice } from '@/components/PushNotice';
import { AppText, Badge, Button, Card, Header, Screen, SkeletonList } from '@/components/ui';
import { useBooking } from '@/hooks/useBookings';
import { useClock } from '@/hooks/useClock';
import { useRebook } from '@/hooks/useRebook';
import { usePrefs } from '@/store/prefs';
import { useTrips } from '@/store/trips';
import type { Alert } from '@/types';
import { formatDate, formatTime } from '@/utils/format';
import { busLegs, legStates, tripStage } from '@/utils/trip';

export const ALERT_POLL_MS = 30_000;
const NO_ALERTS: Alert[] = [];

export default function Trip() {
  const { t } = useTranslation();
  const { bookingId } = useLocalSearchParams<{ bookingId: string }>();
  const lang = usePrefs((s) => s.language);
  const { booking, saved, gone, loading, error, online, refetch } = useBooking(bookingId);
  const alerts = useTrips((s) => s.alerts[bookingId] ?? NO_ALERTS);
  const mark = useTrips((s) => s.feedback[bookingId]);
  const focused = useIsFocused();
  const now = useClock();
  const rebook = useRebook();

  const poll = useQuery({
    queryKey: ['alerts', bookingId],
    queryFn: async () => {
      const response = await getAlerts(bookingId);
      // Keep each alert first, then acknowledge it. A lost answer or a failed acknowledgement only means the
      // next poll returns it again (the store ignores alerts it already has).
      useTrips.getState().addAlerts(bookingId, response.alerts);
      await Promise.allSettled(response.alerts.flatMap((a) => (a.id ? [markAlertRead(a.id)] : [])));
      return response;
    },
    enabled: !WEB_DEMO && focused && booking !== null,
    refetchInterval: ALERT_POLL_MS,
    staleTime: 0,
    gcTime: 0,
    retry: false,
  });

  const back = () => (router.canGoBack() ? router.back() : router.replace('/trips'));
  const header = <Header title={t('trip.title')} onBack={back} />;
  const journey = booking?.journey;

  if (!booking || !journey || !saved) {
    return (
      <Screen testID="trip" header={header}>
        {loading ? (
          <SkeletonList rows={4} testID="trip-loading" />
        ) : (
          <EmptyOrErrorState
            testID="trip-missing"
            illustration="trips"
            title={t(gone ? 'ticket.notFound' : 'trip.missing')}
            message={gone ? undefined : online && error ? errorText(error, t, lang) : t('ticket.notSaved')}
            actions={[
              ...(gone ? [] : [{ label: t('common.retry'), onPress: () => void refetch(), disabled: !online }]),
              {
                label: t('ticket.allTrips'),
                onPress: () => router.dismissTo('/trips'),
                variant: 'secondary' as const,
              },
            ]}
          />
        )}
      </Screen>
    );
  }

  const legs = journey.legs;
  const stage = tripStage(legs, now);
  const rebookFrom = alerts.findIndex((a) => a.suggested_action === REBOOK);
  // Feedback is about a ride taken: offered once a bus has left, until something was sent.
  const rode = busLegs(journey).some((leg) => Date.parse(leg.depart) <= Date.parse(now));
  const canRate = (rode || stage === 'finished') && !mark && booking.rated !== true;
  const lastLeg = legs[legs.length - 1]!;

  return (
    <Screen testID="trip" header={header}>
      {!online ? (
        <EmptyOrErrorState testID="offline" icon="cloud-off-outline" title={t('errors.offline')} />
      ) : null}

      <Card testID="trip-status">
        <Badge
          tone={stage === 'finished' ? 'low' : stage === 'underway' ? 'medium' : 'estimate'}
          icon={
            stage === 'finished' ? 'flag-checkered' : stage === 'underway' ? 'map-marker-radius' : 'clock-start'
          }
          label={
            stage === 'before'
              ? t('trip.before', { time: formatTime(legs[0].depart, lang) })
              : t(`trip.${stage}`)
          }
        />
        <AppText variant="small" muted numeric>
          {`${formatDate(legs[0].depart, lang)} · ${formatTime(legs[0].depart, lang)} – ${formatTime(lastLeg.arrive, lang)}`}
        </AppText>
        {saved.destinationName ? (
          <AppText weight="medium">{t('results.to', { place: saved.destinationName })}</AppText>
        ) : null}
      </Card>

      {WEB_DEMO ? (
        <>
          <AppText variant="heading">{t('trip.alerts')}</AppText>
          <PushNotice />
        </>
      ) : (
        <>
          <AppText variant="heading">{t('trip.alerts')}</AppText>
          {rebook.failure ? (
            <EmptyOrErrorState testID="rebook-error" title={t('errors.title')} message={rebook.failure} />
          ) : null}
          {alerts.length === 0 ? (
            <AppText muted testID="no-alerts">
              {t('trip.noAlerts')}
            </AppText>
          ) : (
            alerts.map((alert, index) => (
              <AlertCard
                key={alert.id ?? `${alert.type}-${alert.message}`}
                alert={alert}
                action={
                  index === rebookFrom
                    ? {
                        onPress: () => rebook.find(saved),
                        busy: rebook.pending,
                        disabled: !online,
                      }
                    : undefined
                }
              />
            ))
          )}
          <AppText variant="caption" muted testID="alert-note">
            {!online ? t('trip.alertsOffline') : poll.isError ? t('trip.alertsFailed') : t('trip.checking')}
          </AppText>
          <PushNotice />
        </>
      )}

      <LegTimeline
        journey={journey}
        startName={saved.startName ?? t('results.start')}
        destinationName={saved.destinationName ?? t('results.destination')}
        states={legStates(legs, now)}
      />

      <Button
        testID="trip-ticket"
        label={t('trip.showTicket')}
        icon="qrcode"
        variant="secondary"
        onPress={() => router.push(`/ticket/${booking.booking_id}`)}
      />
      {canRate ? (
        <Button
          testID="trip-rate"
          label={t('trips.rate')}
          icon="star-outline"
          onPress={() => router.push(`/feedback/${booking.booking_id}`)}
        />
      ) : null}
    </Screen>
  );
}
