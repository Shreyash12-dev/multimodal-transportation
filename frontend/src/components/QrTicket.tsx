// The demo ticket (S12): QR code, id, validity and price, with "DEMO TICKET" written across all of it. The
// watermark takes no props: there is no way to render a ticket without it (CLAUDE.md rule 9).
import { useTranslation } from 'react-i18next';
import { View } from 'react-native';
import QRCode from 'react-native-qrcode-svg';

import { DEMO_WATERMARK } from '@/i18n/content';
import { usePrefs } from '@/store/prefs';
import { palettes, radius, size, spacing, useTheme, watermark } from '@/theme';
import type { BookingResponse } from '@/types';
import { formatDateTime, formatInr, localDigits } from '@/utils/format';

import { AppText, Badge, Card, DataRow, Row } from './ui';

function Watermark() {
  const { t } = useTranslation();
  const { colors } = useTheme();
  const local = t('ticket.watermark');
  return (
    <View
      testID="ticket-watermark"
      // Said once by the "Demo ticket" badge.
      accessibilityElementsHidden
      importantForAccessibility="no-hide-descendants"
      aria-hidden
      style={{
        position: 'absolute',
        top: 0,
        left: 0,
        right: 0,
        bottom: 0,
        alignItems: 'center',
        justifyContent: 'space-around',
        pointerEvents: 'none',
      }}
    >
      {Array.from({ length: watermark.rows }, (_, row) => (
        <View key={row} style={{ opacity: watermark.opacity, transform: [{ rotate: watermark.angle }] }}>
          {/* English in every language; hi and mr alternate it with their own words. */}
          <AppText variant="display" color={colors.danger} center maxFontSizeMultiplier={1}>
            {row % 2 === 1 ? local : DEMO_WATERMARK}
          </AppText>
        </View>
      ))}
    </View>
  );
}

export function QrTicket({ booking, expired }: { booking: BookingResponse; expired?: boolean }) {
  const { t } = useTranslation();
  const lang = usePrefs((s) => s.language);
  const { ticket, booking_id: id } = booking;
  // A scanner needs dark squares on a light ground, in dark mode too.
  const ink = palettes.light.text;
  const paper = palettes.light.surface;
  return (
    <Card testID="qr-ticket">
      <View style={{ gap: spacing.md }}>
        <Row style={{ justifyContent: 'center' }}>
          <Badge tone="high" icon="ticket-confirmation-outline" label={t('ticket.demoTicket')} />
          {booking.status === 'cancelled' ? (
            <Badge tone="high" icon="cancel" label={t('trips.status.cancelled')} />
          ) : expired ? (
            <Badge tone="estimate" icon="clock-alert-outline" label={t('ticket.expired')} />
          ) : (
            <Badge tone="low" icon="check-circle-outline" label={t('trips.status.confirmed')} />
          )}
        </Row>
        <View
          testID="ticket-qr-box"
          accessible
          accessibilityRole="image"
          accessibilityLabel={t('ticket.qr', { id })}
          style={{
            alignSelf: 'center',
            backgroundColor: paper,
            borderRadius: radius.control,
            padding: size.qrQuiet,
          }}
        >
          {/* Level H: the code still reads with the watermark across it. */}
          <QRCode value={ticket.qr_payload} size={size.qr} color={ink} backgroundColor={paper} ecl="H" />
        </View>
        <DataRow testID="ticket-id" label={t('ticket.bookingId')} value={id} />
        <DataRow
          testID="ticket-from"
          label={t('ticket.validFrom')}
          value={formatDateTime(ticket.valid_from, lang)}
        />
        <DataRow testID="ticket-to" label={t('ticket.validTo')} value={formatDateTime(ticket.valid_to, lang)} />
        {booking.passengers != null ? (
          <DataRow label={t('booking.passengers')} value={localDigits(String(booking.passengers), lang)} />
        ) : null}
        <DataRow
          testID="ticket-cost"
          label={t('booking.total')}
          value={formatInr(booking.total_cost_inr, lang)}
        />
        <AppText variant="small" muted center>
          {t('ticket.notValid')}
        </AppText>
        <Watermark />
      </View>
    </Card>
  );
}
