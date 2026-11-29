// The top bar of an inner screen: back, title, optional action.
import type { ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { border, size, spacing, useTheme } from '@/theme';

import { IconButton } from './Button';
import { AppText } from './Text';

export function Header({ title, onBack, action }: { title: string; onBack?: () => void; action?: ReactNode }) {
  const { colors } = useTheme();
  const { t } = useTranslation();
  const { top } = useSafeAreaInsets();
  return (
    <View style={{ backgroundColor: colors.surface, borderBottomWidth: border.thin, borderColor: colors.border, paddingTop: top }}>
      <View
        style={{
          width: '100%',
          maxWidth: size.contentMax,
          alignSelf: 'center',
          minHeight: size.button,
          flexDirection: 'row',
          alignItems: 'center',
          gap: spacing.sm,
          paddingHorizontal: onBack ? spacing.xs : spacing.lg,
          paddingVertical: spacing.xs,
        }}
      >
        {onBack ? (
          <IconButton icon="arrow-left" label={t('common.back')} onPress={onBack} variant="plain" testID="header-back" />
        ) : null}
        <AppText variant="heading" style={{ flex: 1 }}>
          {title}
        </AppText>
        {action}
      </View>
    </View>
  );
}
