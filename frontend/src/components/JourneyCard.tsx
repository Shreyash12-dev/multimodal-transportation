// One recommended journey on Results (S07). Everything shown comes from the response; nothing is worked out
// here beyond formatting.
import { memo } from 'react';
import { useTranslation } from 'react-i18next';
import { View } from 'react-native';

import { reasonText, removedText } from '@/i18n/codes';
import { useDistance, usePrefs } from '@/store/prefs';
import { spacing, useTheme } from '@/theme';
import type { NextBusAdvice, Recommendation } from '@/types';
import { formatInr, formatMinutes, formatPercent, formatTime, localDigits } from '@/utils/format';
import { timeIsEstimate } from '@/utils/results';

import { CrowdBadge } from './CrowdBadge';
import { EstimateTag } from './EstimateTag';
import { ModeStrip } from './ModeStrip';
import { NextBusStrip } from './NextBusStrip';
import { SafetyChip } from './SafetyChip';
import { SeatChance } from './SeatChance';
import { AppText, Badge, Button, Card, Chip, Icon, PressableScale, Row } from './ui';

export interface JourneyCardProps {
  recommendation: Recommendation;
  warnings: readonly string[];
  /** config.show_p_on_time: p_on_time is shown only once it is calibrated (CLAUDE.md rule 9). */
  showOnTime: boolean;
  /** latest_safe_departure. The backend works it out for the first option only. */
  leaveBy?: string | null;
  /** next_bus_advice, on the first option only. */
  nextBus?: NextBusAdvice | null;
  /** Why this closest option does not fit the limits (no-route state). */
  removedCode?: string | null;
  onOpen: (journeyId: string) => void;
  onNextBus?: () => void;
}

function Fact({ icon, text }: { icon: 'walk' | 'clock-check-outline'; text: string }) {
  const { colors } = useTheme();
  return (
    <Row wrap={false} style={{ flexShrink: 1 }}>
      <Icon name={icon} color={colors.textMuted} />
      <AppText variant="small" numeric style={{ flexShrink: 1 }}>
        {text}
      </AppText>
    </Row>
  );
}

function JourneyCardView({
  recommendation,
  warnings,
  showOnTime,
  leaveBy,
  nextBus,
  removedCode,
  onOpen,
  onNextBus,
}: JourneyCardProps) {
  const { t } = useTranslation();
  const lang = usePrefs((s) => s.language);
  const distance = useDistance();
  const { rank, score, journey, metrics, reasons } = recommendation;
  const open = () => onOpen(journey.journey_id);
  const number = localDigits(String(rank), lang);

  return (
    <Card testID="journey-card" selected={rank === 1 && !removedCode}>
      {/* The whole summary opens the route; a screen reader reads its parts and uses the button below. */}
      <PressableScale
        testID={`open-${journey.journey_id}`}
        onPress={open}
        accessible={false}
        focusable={false}
        style={{ gap: spacing.md }}
      >
        <Row style={{ justifyContent: 'space-between' }}>
          <AppText variant="heading">{t('results.option', { rank: number })}</AppText>
          <AppText variant="small" muted numeric>
            {t('results.score', { score: localDigits(`${Math.round(score * 100)}/100`, lang) })}
          </AppText>
        </Row>
        {removedCode ? (
          <Badge tone="high" icon="close-circle-outline" label={removedText(removedCode, t)} />
        ) : null}
        <ModeStrip legs={journey.legs} warnings={warnings} />

        <Row style={{ justifyContent: 'space-between', alignItems: 'flex-start' }}>
          <View style={{ gap: spacing.xs, flexShrink: 1 }}>
            <AppText variant="title" numeric testID="card-time">
              {formatMinutes(metrics.time_min_p50, lang)}
            </AppText>
            <AppText variant="small" muted numeric>
              {t('results.upTo', { time: formatMinutes(metrics.time_min_p90, lang) })}
            </AppText>
            {timeIsEstimate(journey, warnings) ? (
              <View testID="time-estimate">
                <EstimateTag />
              </View>
            ) : null}
          </View>
          <View style={{ gap: spacing.xs, alignItems: 'flex-end' }}>
            <AppText variant="title" numeric testID="card-cost">
              {formatInr(metrics.total_cost_inr, lang, metrics.cost_is_estimate)}
            </AppText>
            {metrics.cost_is_estimate ? (
              <View testID="cost-estimate">
                <EstimateTag />
              </View>
            ) : null}
          </View>
        </Row>

        {/* Crowd, seat chance and safety are model estimates, whatever answered. */}
        <CrowdBadge level={metrics.crowd_level} estimate />
        <SeatChance value={metrics.seat_chance} />
        <Fact
          icon="walk"
          text={t('results.walkDistance', { distance: distance(metrics.walk_m) })}
        />
        <SafetyChip score={metrics.safety_score} />

        {showOnTime ? (
          <Row testID="on-time">
            <Fact
              icon="clock-check-outline"
              text={t('results.onTime', { percent: formatPercent(metrics.p_on_time, lang) })}
            />
            <EstimateTag />
          </Row>
        ) : leaveBy ? (
          <View testID="leave-by">
            <Fact icon="clock-check-outline" text={t('results.leaveBy', { time: formatTime(leaveBy, lang) })} />
          </View>
        ) : null}

        <Row>
          {(reasons ?? []).map((code) => {
            const text = reasonText(code, t, lang, showOnTime);
            return text ? <Chip key={code} testID={`reason-${code}`} label={text} icon="check" /> : null;
          })}
        </Row>
      </PressableScale>

      {nextBus && onNextBus ? (
        <NextBusStrip advice={nextBus} warnings={warnings} onPress={onNextBus} />
      ) : null}

      <Button
        testID={`view-${journey.journey_id}`}
        label={t('results.viewRoute')}
        icon="map-outline"
        variant="secondary"
        onPress={open}
      />
    </Card>
  );
}

/** Memoised: a long list must not redraw every card when one thing changes. */
export const JourneyCard = memo(JourneyCardView);
