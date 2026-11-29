// The yellow banner for a response's warning codes (Frontend Guide §8).
import { useEffect } from 'react';
import { useTranslation } from 'react-i18next';
import { View } from 'react-native';

import { warningKeys } from '@/i18n/codes';
import { radius, spacing, useTheme } from '@/theme';

import { AppText, Icon } from './ui';

export function WarningsBanner({ warnings }: { warnings?: readonly string[] }) {
  const { t } = useTranslation();
  const { colors } = useTheme();
  const { keys, unknown } = warningKeys(warnings ?? []);
  const unknownText = unknown.join(', ');

  useEffect(() => {
    if (unknownText) console.debug(`warning codes without a message: ${unknownText}`);
  }, [unknownText]);

  if (keys.length === 0) return null;
  return (
    <View
      testID="warnings-banner"
      accessibilityRole="alert"
      style={{
        flexDirection: 'row',
        gap: spacing.sm,
        backgroundColor: colors.warningBg,
        borderColor: colors.warningBorder,
        borderWidth: 1,
        borderRadius: radius.md,
        padding: spacing.md,
      }}
    >
      <Icon name="warning" color={colors.warningText} />
      <View style={{ flex: 1, gap: spacing.xs }}>
        {keys.map((key) => (
          <AppText key={key} variant="small" color={colors.warningText}>
            {t(`warnings.${key}`)}
          </AppText>
        ))}
      </View>
    </View>
  );
}
