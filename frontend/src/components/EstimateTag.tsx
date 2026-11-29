// Every estimate carries a visible tag (Frontend Guide §1 rule 3).
import { useTranslation } from 'react-i18next';
import { View } from 'react-native';

import { radius, spacing, useTheme } from '@/theme';

import { AppText } from './ui';

export function EstimateTag({ label }: { label?: string }) {
  const { t } = useTranslation();
  const { colors } = useTheme();
  return (
    <View
      accessible
      accessibilityLabel={label ?? t('common.estimateLong')}
      style={{
        alignSelf: 'flex-start',
        borderWidth: 1,
        borderColor: colors.warningBorder,
        backgroundColor: colors.warningBg,
        borderRadius: radius.sm,
        paddingHorizontal: spacing.xs + 2,
      }}
    >
      <AppText variant="small" color={colors.warningText}>
        {label ?? t('common.estimate')}
      </AppText>
    </View>
  );
}
