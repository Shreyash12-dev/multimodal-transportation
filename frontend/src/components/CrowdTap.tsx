// One bus of the trip (S14): tap how full it was, then whether you could board. Two taps send the answer.
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { View } from 'react-native';

import { usePrefs } from '@/store/prefs';
import { spacing, type BadgeTone } from '@/theme';
import type { CrowdFeedback } from '@/types';
import { formatTime } from '@/utils/format';
import type { BusLeg, FeedbackMark } from '@/utils/trip';

import { AppText, Badge, Button, Card, ChoiceTile, ModeBadge, Row, type IconName } from './ui';

export type CrowdAnswer = CrowdFeedback['crowd'];

// The values POST /v1/feedback takes, in the order they are shown.
export const CROWD_ANSWERS: { value: CrowdAnswer; icon: IconName; tone: BadgeTone }[] = [
  { value: 'Empty', icon: 'seat-outline', tone: 'low' },
  { value: 'Seats', icon: 'seat', tone: 'low' },
  { value: 'Standing', icon: 'human-male', tone: 'medium' },
  { value: 'Packed', icon: 'account-group', tone: 'high' },
];

export function CrowdTap({
  leg,
  stopName,
  sent,
  sending,
  disabled,
  onSend,
}: {
  leg: BusLeg;
  stopName: string;
  /** What was already sent for this leg. */
  sent: FeedbackMark['legs'][string] | undefined;
  sending: boolean;
  disabled: boolean;
  onSend: (crowd: CrowdAnswer, couldBoard: boolean) => void;
}) {
  const { t } = useTranslation();
  const lang = usePrefs((s) => s.language);
  const [crowd, setCrowd] = useState<CrowdAnswer | null>(null);
  const route = leg.route_short_name ?? leg.route_id.split(':')[1] ?? leg.route_id;

  return (
    <Card testID={`crowd-${leg.leg_id}`}>
      <Row>
        <ModeBadge mode="bus" routeId={leg.route_id} label={t('feedback.bus', { route })} />
        <AppText variant="small" muted style={{ flexShrink: 1 }}>
          {t('feedback.boardedAt', { stop: stopName, time: formatTime(leg.depart, lang) })}
        </AppText>
      </Row>

      {sent ? (
        <View testID={`crowd-sent-${leg.leg_id}`} style={{ gap: spacing.sm }} accessibilityLiveRegion="polite">
          <Badge
            tone="low"
            icon="check-circle-outline"
            label={t('feedback.sent', { crowd: t(`feedback.crowd.${sent.crowd}`) })}
          />
          <AppText variant="small" muted>
            {`${t('feedback.couldBoard')} ${t(sent.could_board ? 'feedback.yes' : 'feedback.no')}`}
          </AppText>
        </View>
      ) : (
        <>
          <AppText variant="heading">{t('feedback.howFull')}</AppText>
          <Row>
            {CROWD_ANSWERS.map((answer) => (
              <ChoiceTile
                key={answer.value}
                testID={`tap-${leg.leg_id}-${answer.value}`}
                label={t(`feedback.crowd.${answer.value}`)}
                icon={answer.icon}
                tone={answer.tone}
                selected={crowd === answer.value}
                disabled={disabled || sending}
                onPress={() => setCrowd(answer.value)}
              />
            ))}
          </Row>
          {crowd ? (
            <View style={{ gap: spacing.sm }} accessibilityLiveRegion="polite">
              <AppText variant="heading">{t('feedback.couldBoard')}</AppText>
              {sending ? <AppText muted>{t('feedback.sending')}</AppText> : null}
              <Row wrap={false}>
                <Button
                  testID={`board-yes-${leg.leg_id}`}
                  label={t('feedback.yes')}
                  icon="check"
                  busy={sending}
                  disabled={disabled}
                  onPress={() => onSend(crowd, true)}
                  style={{ flex: 1 }}
                />
                <Button
                  testID={`board-no-${leg.leg_id}`}
                  label={t('feedback.no')}
                  icon="close"
                  variant="secondary"
                  busy={sending}
                  disabled={disabled}
                  onPress={() => onSend(crowd, false)}
                  style={{ flex: 1 }}
                />
              </Row>
            </View>
          ) : null}
        </>
      )}
    </Card>
  );
}
