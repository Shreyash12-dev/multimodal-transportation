// One booking in the history (S15): when, how, its status, and what can be done with it.
import { useTranslation } from 'react-i18next';

import { usePrefs } from '@/store/prefs';
import type { SavedTicket } from '@/store/trips';
import { spacing } from '@/theme';
import type { BookingResponse } from '@/types';
import { formatDateTime, formatInr, localDigits } from '@/utils/format';
import { endpointName } from '@/utils/results';
import type { Phase } from '@/utils/trip';

import { ModeStrip } from './ModeStrip';
import { AppText, Badge, Button, Card, PressableScale, Row, type IconName } from './ui';

const PHASE_LOOK = {
  upcoming: { tone: 'estimate', icon: 'calendar-clock' },
  active: { tone: 'medium', icon: 'map-marker-radius' },
  past: { tone: 'low', icon: 'flag-checkered' },
} as const satisfies Record<Phase, { tone: string; icon: IconName }>;

export function TripCard({
  booking,
  saved,
  phase,
  toRate,
  onTicket,
  onTrip,
  onRate,
}: {
  booking: BookingResponse;
  saved: SavedTicket | undefined;
  phase: Phase;
  toRate: boolean;
  onTicket: () => void;
  onTrip: () => void;
  onRate: () => void;
}) {
  const { t } = useTranslation();
  const lang = usePrefs((s) => s.language);
  const id = booking.booking_id;
  const legs = booking.journey?.legs;
  const date = formatDateTime(legs?.[0].depart ?? booking.ticket.valid_from, lang);
  // The route in words: where it starts and ends, as far as the booking says.
  const from = legs ? endpointName(legs[0].from, saved?.startName ?? t('results.start')) : null;
  const to = legs
    ? endpointName(legs[legs.length - 1]!.to, saved?.destinationName ?? t('results.destination'))
    : null;
  const cancelled = booking.status === 'cancelled';
  const named = (label: string) => `${label}, ${date}`;

  return (
    <Card testID={`trip-card-${id}`}>
      {/* The summary opens the ticket; a screen reader reads its parts and uses the buttons below. */}
      <PressableScale
        testID={`trip-${id}`}
        onPress={onTicket}
        accessible={false}
        focusable={false}
        style={{ gap: spacing.sm }}
      >
        <AppText weight="semibold" numeric>
          {date}
        </AppText>
        {from && to ? <AppText>{t('booking.fromTo', { from, to })}</AppText> : null}
        {legs ? <ModeStrip legs={legs} /> : null}
        <Row>
          <Badge
            tone={cancelled ? 'high' : 'low'}
            icon={cancelled ? 'cancel' : 'check-circle-outline'}
            label={t(`trips.status.${booking.status}`)}
          />
          <Badge {...PHASE_LOOK[phase]} label={t(`trips.phase.${phase}`)} />
        </Row>
        <AppText variant="small" muted numeric>
          {[
            booking.passengers != null
              ? t('trips.passengers', { n: localDigits(String(booking.passengers), lang) })
              : null,
            formatInr(booking.total_cost_inr, lang),
            t('ticket.demoTicket'),
          ]
            .filter(Boolean)
            .join(' · ')}
        </AppText>
      </PressableScale>

      {toRate ? (
        <Button
          testID={`rate-${id}`}
          label={t('trips.rate')}
          accessibilityLabel={named(t('trips.rate'))}
          icon="star-outline"
          onPress={onRate}
        />
      ) : null}
      {phase !== 'past' && !cancelled ? (
        <Button
          testID={`open-trip-${id}`}
          label={t('ticket.openTrip')}
          accessibilityLabel={named(t('ticket.openTrip'))}
          icon="map-marker-path"
          onPress={onTrip}
        />
      ) : null}
      <Button
        testID={`show-ticket-${id}`}
        label={t('trips.ticket')}
        accessibilityLabel={named(t('trips.ticket'))}
        icon="qrcode"
        variant="secondary"
        onPress={onTicket}
      />
    </Card>
  );
}
