// A journey step by step (S08, S13): each leg with its depart and arrive times and the places they happen at.
// On a trip, the leg under way (or the next one) is marked with words, an icon and a filled ground.
import { useTranslation } from 'react-i18next';
import { View } from 'react-native';

import { useDistance, usePrefs } from '@/store/prefs';
import { border, radius, spacing, useTheme, type BadgeTone } from '@/theme';
import type { Journey, Leg } from '@/types';
import { formatMinutes, formatTime, legMinutes, localDigits } from '@/utils/format';
import { endpointName, legTimeIsEstimate } from '@/utils/results';
import type { LegState } from '@/utils/trip';

import { EstimateTag } from './EstimateTag';
import { AppText, Badge, Card, ModeBadge, Row, useModeColors, type IconName } from './ui';

const STATE_LOOK: Partial<Record<LegState, { tone: BadgeTone; icon: IconName }>> = {
  now: { tone: 'medium', icon: 'map-marker-radius' },
  next: { tone: 'medium', icon: 'progress-clock' },
  done: { tone: 'low', icon: 'check' },
};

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

function Step({
  leg,
  from,
  to,
  warnings,
  state,
}: {
  leg: Leg;
  from: string;
  to: string;
  warnings: readonly string[];
  state?: LegState;
}) {
  const { t } = useTranslation();
  const { colors } = useTheme();
  const lang = usePrefs((s) => s.language);
  const distance = useDistance();
  const pair = useModeColors(leg.mode, leg.route_id);
  const name = [t(`modes.${leg.mode}`), leg.route_short_name].filter(Boolean).join(' ');
  const between = leg.intermediate_stops?.length;
  const look = state ? STATE_LOOK[state] : undefined;
  const current = state === 'now' || state === 'next';
  return (
    <View
      testID={`leg-${leg.leg_id}`}
      accessibilityState={state ? { selected: current } : undefined}
      style={{
        borderLeftWidth: border.rail,
        // The walking badge's fill is too faint for a line.
        borderColor: leg.mode === 'walk' ? colors.controlBorder : pair.bg,
        paddingLeft: spacing.md,
        gap: spacing.xs,
        ...(current
          ? { backgroundColor: colors.sunken, borderRadius: radius.control, padding: spacing.sm }
          : null),
      }}
    >
      {look && state ? (
        <View testID={`leg-state-${state}`}>
          <Badge tone={look.tone} icon={look.icon} label={t(`trip.${state}`)} />
        </View>
      ) : null}
      <Row>
        <ModeBadge mode={leg.mode} routeId={leg.route_id} label={name} />
        <AppText variant="small" muted numeric>
          {`${formatMinutes(legMinutes(leg), lang)} · ${distance(leg.distance_m)}`}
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
  states,
}: {
  journey: Journey;
  warnings?: readonly string[];
  startName: string;
  destinationName: string;
  /** One per leg, on the trip screen. */
  states?: LegState[];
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
          state={states?.[i]}
          from={endpointName(leg.from, i === 0 ? startName : t('route.unknown'))}
          to={endpointName(leg.to, i === last ? destinationName : t('route.unknown'))}
        />
      ))}
    </Card>
  );
}
