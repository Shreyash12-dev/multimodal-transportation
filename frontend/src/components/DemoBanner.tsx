// The web demo's permanent banner, above every screen: this is sample data. It cannot be closed.
import { useTranslation } from 'react-i18next';
import { Linking } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import { border, size, spacing, useTheme } from '@/theme';

import { AppText, Icon, PressableScale } from './ui';

export const README_URL = 'https://github.com/Shreyash12-dev/multimodal-transportation#readme';

export function DemoBanner() {
  const { t } = useTranslation();
  const { colors, badges } = useTheme();
  return (
    <SafeAreaView edges={['top', 'left', 'right']} style={{ backgroundColor: badges.medium.bg }}>
      <PressableScale
        testID="demo-banner"
        accessibilityRole="link"
        accessibilityLabel={t('demo.banner')}
        accessibilityHint={t('demo.bannerHint')}
        onPress={() => void Linking.openURL(README_URL)}
        style={{
          flexDirection: 'row',
          alignItems: 'center',
          justifyContent: 'center',
          gap: spacing.sm,
          minHeight: size.touch,
          paddingHorizontal: spacing.lg,
          paddingVertical: spacing.xs,
          borderBottomWidth: border.thin,
          borderColor: colors.border,
        }}
      >
        <Icon name="information-outline" size={size.iconSm} color={badges.medium.fg} />
        <AppText variant="caption" weight="semibold" color={badges.medium.fg} style={{ flexShrink: 1 }}>
          {t('demo.banner')}
        </AppText>
      </PressableScale>
    </SafeAreaView>
  );
}
