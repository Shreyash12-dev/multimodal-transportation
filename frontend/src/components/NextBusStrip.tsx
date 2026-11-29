// "Take this bus" or "Wait N more minutes" on the best option; opens the next-bus advisor (S09).
import { useTranslation } from 'react-i18next';
import { View } from 'react-native';

import { isScheduleBased } from '@/i18n/codes';
import { usePrefs } from '@/store/prefs';
import { border, radius, spacing, useTheme } from '@/theme';
import type { NextBusAdvice } from '@/types';
import { localDigits } from '@/utils/format';

import { ScheduleTag } from './ScheduleTag';
import { ListItem } from './ui';

/** The decision in words; softer when it rests on the timetable alone. */
export function useAdviceTitle(advice: NextBusAdvice, warnings: readonly string[]): string {
  const { t } = useTranslation();
  const lang = usePrefs((s) => s.language);
  const soft = isScheduleBased(advice.reason_code, warnings);
  if (advice.decision === 'wait') {
    const minutes = localDigits(String(Math.round(advice.extra_wait_min)), lang);
    return t(soft ? 'nextbus.softWait' : 'nextbus.wait', { minutes });
  }
  return t(soft ? 'nextbus.softTakeNow' : 'nextbus.takeNow');
}

export function NextBusStrip({
  advice,
  warnings,
  onPress,
}: {
  advice: NextBusAdvice;
  warnings: readonly string[];
  onPress: () => void;
}) {
  const { t } = useTranslation();
  const { colors } = useTheme();
  const title = useAdviceTitle(advice, warnings);
  return (
    <View
      style={{
        borderTopWidth: border.thin,
        borderColor: colors.border,
        borderRadius: radius.control,
        paddingTop: spacing.sm,
        gap: spacing.xs,
      }}
    >
      <ListItem
        testID="next-bus-strip"
        icon={advice.decision === 'wait' ? 'timer-sand' : 'bus-clock'}
        overline={t('nextbus.strip')}
        title={title}
        onPress={onPress}
      />
      {isScheduleBased(advice.reason_code, warnings) ? <ScheduleTag /> : null}
    </View>
  );
}
