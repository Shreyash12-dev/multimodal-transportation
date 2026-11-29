// The permanent red label of the booking screen (Frontend Guide S11): no money ever moves.
import { useTranslation } from 'react-i18next';
import { View } from 'react-native';

import { border, radius, spacing, useTheme } from '@/theme';

import { AppText, Icon } from './ui';

export function DemoPayLabel() {
  const { t } = useTranslation();
  const { badges } = useTheme();
  const red = badges.high;
  return (
    <View
      testID="demo-pay-label"
      accessible
      accessibilityLabel={t('booking.demo')}
      style={{
        flexDirection: 'row',
        alignItems: 'center',
        justifyContent: 'center',
        gap: spacing.sm,
        backgroundColor: red.bg,
        borderWidth: border.strong,
        borderColor: red.fg,
        borderRadius: radius.control,
        paddingHorizontal: spacing.md,
        paddingVertical: spacing.sm,
      }}
    >
      <Icon name="alert-circle-outline" color={red.fg} />
      <AppText weight="semibold" color={red.fg} center style={{ flexShrink: 1 }}>
        {t('booking.demo')}
      </AppText>
    </View>
  );
}
