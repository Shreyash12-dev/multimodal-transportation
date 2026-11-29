// A journey step by step (S08): each leg with its depart and arrive times and the places they happen at.
import { useTranslation } from 'react-i18next';
import { View } from 'react-native';

import { usePrefs } from '@/store/prefs';
import { border, spacing, useTheme } from '@/theme';
import type { Journey, Leg } from '@/types';
import { formatDistance, formatMinutes, formatTime, legMinutes, localDigits } from '@/utils/format';
import { endpointName, legTimeIsEstimate } from '@/utils/results';

import { EstimateTag } from './EstimateTag';
import { AppText, Card, ModeBadge, Row, useModeColors } from './ui';

function Point({ time, name }: { time: string; name: string }) {
  const lang = usePrefs((s) => s.language);
  return (
    <Row wrap={false} style={{ alignItems: 'flex-start' }}>
      <AppText variant="small" weight="semibold" numeric>
        {formatTime(time, lang)}
      </AppText>
      <AppText variant="small" style={{ flex: 1 }}>
        {name}
      </AppText>
    </Row>
  );
}

function Step({ leg, from, to, warnings }: { leg: Leg; from: string; to: string; warnings: readonly string[] }) {
  const { t } = useTranslation();
  const { colors } = useTheme();
  const lang = usePrefs((s) => s.language);
  const pair = useModeColors(leg.mode, leg.route_id);
  const name = [t(`modes.${leg.mode}`), leg.route_short_name].filter(Boolean).join(' ');
  const between = leg.intermediate_stops?.length;
  return (
    <View
      testID={`leg-${leg.leg_id}`}
      style={{
        borderLeftWidth: border.rail,
        // The walking badge's fill is too faint for a line.
        borderColor: leg.mode === 'walk' ? colors.controlBorder : pair.bg,
        paddingLeft: spacing.md,
        gap: spacing.xs,
      }}
    >
      <Row>
        <ModeBadge mode={leg.mode} routeId={leg.route_id} label={name} />
        <AppText variant="small" muted numeric>
          {`${formatMinutes(legMinutes(leg), lang)} · ${formatDistance(leg.distance_m, lang)}`}
        </AppText>
        {legTimeIsEstimate(leg, warnings) ? <EstimateTag /> : null}
      </Row>
      <Point time={leg.depart} name={from} />
      {between ? (
        <AppText variant="caption" muted numeric>
          {t('route.stopsBetween', { n: localDigits(String(between), lang) })}
        </AppText>
      ) : null}
      <Point time={leg.arrive} name={to} />
    </View>
  );
}

export function LegTimeline({
  journey,
  warnings = [],
  startName,
  destinationName,
}: {
  journey: Journey;
  warnings?: readonly string[];
  startName: string;
  destinationName: string;
}) {
  const { t } = useTranslation();
  const last = journey.legs.length - 1;
  return (
    <Card testID="leg-timeline">
      <AppText variant="heading">{t('route.timeline')}</AppText>
      {journey.legs.map((leg, i) => (
        <Step
          key={leg.leg_id}
          leg={leg}
          warnings={warnings}
          from={endpointName(leg.from, i === 0 ? startName : t('route.unknown'))}
          to={endpointName(leg.to, i === last ? destinationName : t('route.unknown'))}
        />
      ))}
    </Card>
  );
}
