// S14 Crowd feedback tap and rating. A crowd answer carries the route, the boarding stop, the time, the level
// and whether you boarded: never a name or a phone number.
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { router, useLocalSearchParams } from 'expo-router';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { sendFeedback } from '@/api/feedback';
import { CrowdTap, type CrowdAnswer } from '@/components/CrowdTap';
import { EmptyOrErrorState } from '@/components/EmptyOrErrorState';
import { errorText } from '@/components/errorText';
import { AppText, Button, Card, Header, Screen, SkeletonList, StarRating } from '@/components/ui';
import { useBooking } from '@/hooks/useBookings';
import { usePrefs } from '@/store/prefs';
import { useTrips } from '@/store/trips';
import type { FeedbackRequest } from '@/types';
import { localDigits } from '@/utils/format';
import { endpointName } from '@/utils/results';
import { busLegs, type BusLeg } from '@/utils/trip';

interface Outgoing {
  body: FeedbackRequest;
  legId?: string;
}

export default function Feedback() {
  const { t } = useTranslation();
  const { bookingId } = useLocalSearchParams<{ bookingId: string }>();
  const lang = usePrefs((s) => s.language);
  const { booking, gone, loading, error, online, refetch } = useBooking(bookingId);
  const mark = useTrips((s) => s.feedback[bookingId]);
  const client = useQueryClient();
  const [stars, setStars] = useState(0);

  const send = useMutation({
    mutationFn: ({ body }: Outgoing) => sendFeedback(body),
    networkMode: 'always',
    onSuccess: (_, { body, legId }) => {
      const trips = useTrips.getState();
      if (legId && body.feedback) {
        const { crowd, could_board } = body.feedback;
        trips.markLeg(bookingId, legId, { crowd, could_board });
      }
      if (body.rating) trips.markStars(bookingId, body.rating.stars);
      void client.invalidateQueries({ queryKey: ['bookings'] });
    },
  });

  const back = () => (router.canGoBack() ? router.back() : router.replace('/trips'));
  const toTrips = () => router.dismissTo('/trips');
  const header = <Header title={t('feedback.title')} onBack={back} />;

  if (!booking?.journey) {
    return (
      <Screen testID="feedback" header={header}>
        {loading ? (
          <SkeletonList rows={3} testID="feedback-loading" />
        ) : (
          <EmptyOrErrorState
            testID="feedback-missing"
            illustration="trips"
            title={t(gone ? 'ticket.notFound' : 'trip.missing')}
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

  const legs = busLegs(booking.journey);
  const rated = mark?.stars;
  const ratedBefore = rated === undefined && booking.rated === true;
  // Chosen stars that have not been sent travel with the next crowd answer.
  const rating = stars > 0 && rated === undefined && !ratedBefore ? { booking_id: bookingId, stars } : null;

  const sendLeg = (leg: BusLeg, crowd: CrowdAnswer, couldBoard: boolean) => {
    if (send.isPending) return;
    send.mutate({
      legId: leg.leg_id,
      body: {
        feedback: {
          route_id: leg.route_id,
          stop_id: leg.from.stop_id,
          time: leg.depart,
          crowd,
          could_board: couldBoard,
        },
        ...(rating ? { rating } : {}),
      },
    });
  };

  return (
    <Screen testID="feedback" header={header}>
      <AppText muted>{t('feedback.intro')}</AppText>
      {!online ? (
        <EmptyOrErrorState testID="offline" icon="cloud-off-outline" title={t('feedback.offline')} />
      ) : null}
      {send.isError ? (
        <EmptyOrErrorState
          testID="feedback-error"
          title={t('feedback.failed')}
          message={errorText(send.error, t, lang)}
          actions={[
            {
              label: t('common.retry'),
              onPress: () => send.mutate(send.variables),
              disabled: !online,
              testID: 'feedback-retry',
            },
          ]}
        />
      ) : null}

      {legs.length === 0 ? <AppText testID="no-bus">{t('feedback.noBus')}</AppText> : null}
      {legs.map((leg) => (
        <CrowdTap
          key={leg.leg_id}
          leg={leg}
          stopName={endpointName(leg.from, t('route.unknown'))}
          sent={mark?.legs[leg.leg_id]}
          sending={send.isPending && send.variables.legId === leg.leg_id}
          disabled={!online || send.isPending}
          onSend={(crowd, couldBoard) => sendLeg(leg, crowd, couldBoard)}
        />
      ))}

      <Card testID="rating">
        <AppText variant="heading">{t('feedback.rating')}</AppText>
        {rated !== undefined ? (
          <AppText testID="rated" accessibilityLiveRegion="polite">
            {t('feedback.rated', { n: localDigits(String(rated), lang) })}
          </AppText>
        ) : ratedBefore ? (
          <AppText testID="rated-before">{t('feedback.ratedBefore')}</AppText>
        ) : (
          <>
            <StarRating
              value={stars}
              onChange={setStars}
              labelFor={(n) => t('feedback.star', { n: localDigits(String(n), lang) })}
              disabled={send.isPending}
            />
            {stars > 0 ? (
              <>
                <AppText center muted>
                  {t('feedback.star', { n: localDigits(String(stars), lang) })}
                </AppText>
                <Button
                  testID="send-rating"
                  label={t('feedback.sendRating')}
                  variant="secondary"
                  busy={send.isPending && !send.variables.legId}
                  disabled={!online || send.isPending}
                  onPress={() => rating && send.mutate({ body: { rating } })}
                />
              </>
            ) : null}
          </>
        )}
      </Card>

      <Button testID="feedback-done" label={t('feedback.finish')} variant="ghost" onPress={toTrips} />
    </Screen>
  );
}
