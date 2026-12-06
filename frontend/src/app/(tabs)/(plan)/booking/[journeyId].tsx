// S11 Booking review and demo payment: the trip, how many travel, what it costs, and one button. Payment is
// always demo, and the red label saying so stays on screen.
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { router, useLocalSearchParams } from 'expo-router';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { book } from '@/api/booking';
import { isApiError } from '@/api/errors';
import { CrowdBadge } from '@/components/CrowdBadge';
import { DemoPayLabel } from '@/components/DemoPayLabel';
import { EmptyOrErrorState } from '@/components/EmptyOrErrorState';
import { errorText } from '@/components/errorText';
import { EstimateTag } from '@/components/EstimateTag';
import { ModeStrip } from '@/components/ModeStrip';
import { AppText, Button, Card, DataRow, Header, Screen, showToast, Stepper } from '@/components/ui';
import { useOnline } from '@/hooks/useOnline';
import { useTripNames } from '@/hooks/useTripNames';
import { usePlan } from '@/store/plan';
import { useDistance, usePrefs } from '@/store/prefs';
import { useTrips } from '@/store/trips';
import { useTheme } from '@/theme';
import type { BookingRequest, BookingResponse } from '@/types';
import { bookingFare } from '@/utils/booking';
import { formatDateTime, formatInr, formatMinutes, localDigits } from '@/utils/format';
import { findRecommendation, journeyNames, timeIsEstimate } from '@/utils/results';

const MAX_PASSENGERS = 4;

export default function Booking() {
  const { t } = useTranslation();
  const { colors } = useTheme();
  const { journeyId } = useLocalSearchParams<{ journeyId: string }>();
  const lang = usePrefs((s) => s.language);
  const distance = useDistance();
  const response = usePlan((s) => s.lastResults);
  const request = usePlan((s) => s.lastResultsRequest);
  const { startName, destinationName } = useTripNames();
  const online = useOnline();
  const client = useQueryClient();
  const [passengers, setPassengers] = useState(1);
  const recommendation = findRecommendation(response, journeyId);

  const back = () => (router.canGoBack() ? router.back() : router.replace('/results'));
  const planAgain = () => router.dismissTo('/plan');

  const confirm = useMutation({
    mutationFn: (body: BookingRequest) => book(body),
    networkMode: 'always',
    onSuccess: (result: BookingResponse, sent) => {
      const journey = recommendation?.journey ?? null;
      const names = journey ? journeyNames(journey, startName, destinationName) : null;
      useTrips.getState().saveBookings(
        [{ ...result, journey: result.journey ?? journey, passengers: result.passengers ?? sent.passengers }],
        { request, ...names },
      );
      void client.invalidateQueries({ queryKey: ['bookings'] });
      // The backend answers a repeated booking of the same option with the first ticket.
      if (result.passengers != null && result.passengers !== sent.passengers) {
        showToast(
          t('booking.alreadyBooked', { n: localDigits(String(result.passengers), lang) }),
          'information-outline',
        );
      }
      // Leave the review behind: the Plan tab goes back to Results, the ticket opens in Trips.
      router.dismissTo('/results');
      router.push(`/ticket/${result.booking_id}`, { withAnchor: true });
    },
  });

  const header = <Header title={t('booking.title')} onBack={back} />;
  // The plan the backend holds expires after 24 hours (404).
  const expired = isApiError(confirm.error) && confirm.error.status === 404;

  if (!response || !recommendation || expired) {
    return (
      <Screen testID="booking" header={header}>
        <DemoPayLabel />
        <EmptyOrErrorState
          testID={expired ? 'booking-expired' : 'booking-missing'}
          illustration="trips"
          title={t(expired ? 'booking.expired' : 'route.missing')}
          message={t('booking.expiredBody')}
          actions={[
            { label: t('booking.planAgain'), onPress: planAgain, variant: 'cta', testID: 'booking-plan-again' },
          ]}
        />
      </Screen>
    );
  }

  const { rank, journey, metrics } = recommendation;
  const warnings = response.warnings ?? [];
  const first = journey.legs[0];
  const last = journey.legs[journey.legs.length - 1]!;
  const estimate = metrics.cost_is_estimate;
  const names = journeyNames(journey, startName, destinationName);
  const fare = bookingFare(metrics, journey, passengers);
  const total = fare.total;

  return (
    <Screen
      testID="booking"
      header={header}
      footer={
        <>
          <DemoPayLabel />
          {!online ? (
            <AppText variant="small" color={colors.danger} center testID="booking-offline">
              {t('booking.offline')}
            </AppText>
          ) : null}
          <Button
            testID="booking-confirm"
            label={t('booking.confirm')}
            icon="ticket-confirmation-outline"
            variant="cta"
            busy={confirm.isPending}
            disabled={!online}
            onPress={() =>
              confirm.mutate({
                journey_id: journey.journey_id,
                request_id: response.request_id,
                passengers,
                payment_mode: 'demo',
              })
            }
          />
        </>
      }
    >
      {confirm.isError ? (
        <EmptyOrErrorState
          testID="booking-error"
          title={t('booking.failed')}
          message={errorText(confirm.error, t, lang)}
        />
      ) : null}

      <Card testID="booking-summary">
        <AppText variant="heading">{t('results.option', { rank: localDigits(String(rank), lang) })}</AppText>
        <AppText weight="medium">
          {t('booking.fromTo', { from: names.startName, to: names.destinationName })}
        </AppText>
        <ModeStrip legs={journey.legs} warnings={warnings} />
        <DataRow label={t('booking.leaves')} value={formatDateTime(first.depart, lang)} />
        <DataRow label={t('booking.arrives')} value={formatDateTime(last.arrive, lang)}>
          {timeIsEstimate(journey, warnings) ? <EstimateTag /> : null}
        </DataRow>
        <DataRow label={t('route.timeTypical')} value={formatMinutes(metrics.time_min_p50, lang)}>
          {timeIsEstimate(journey, warnings) ? <EstimateTag /> : null}
        </DataRow>
        <DataRow label={t('route.walking')} value={distance(metrics.walk_m)} />
        <DataRow label={t('route.crowd')}>
          <CrowdBadge level={metrics.crowd_level} estimate />
        </DataRow>
      </Card>

      <Card>
        <Stepper
          label={t('booking.passengers')}
          valueText={localDigits(String(passengers), lang)}
          onMinus={() => setPassengers((n) => Math.max(1, n - 1))}
          onPlus={() => setPassengers((n) => Math.min(MAX_PASSENGERS, n + 1))}
        />
      </Card>

      <Card testID="booking-cost">
        <DataRow
          testID="booking-per-person"
          label={t('booking.perPerson')}
          value={formatInr(fare.perPerson, lang, estimate && fare.perVehicle === 0)}
        >
          {estimate && fare.perVehicle === 0 ? <EstimateTag /> : null}
        </DataRow>
        {fare.perVehicle > 0 ? (
          <DataRow
            testID="booking-per-vehicle"
            label={t('booking.perVehicle', { n: localDigits(String(fare.vehicles), lang) })}
            value={formatInr(fare.perVehicle, lang, estimate)}
          >
            {estimate ? <EstimateTag /> : null}
          </DataRow>
        ) : null}
        <DataRow testID="booking-total" label={t('booking.total')} value={formatInr(total, lang, estimate)}>
          {estimate ? <EstimateTag /> : null}
        </DataRow>
        <DataRow label={t('booking.payment')} value={t('booking.paymentDemo')} />
      </Card>
    </Screen>
  );
}
