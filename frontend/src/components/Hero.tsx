// The Plan hub's header: the question the app answers. The first card below overlaps it.
import { View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { radius, size, spacing, useTheme } from '@/theme';

import { AppText } from './ui';

export function Hero({ title, subtitle }: { title: string; subtitle: string }) {
  const { colors } = useTheme();
  const { top } = useSafeAreaInsets();
  return (
    <View
      testID="hero"
      style={{ backgroundColor: colors.hero.bg, paddingTop: top + spacing.xl, paddingBottom: size.heroOverlap + spacing.xl }}
    >
      <View style={{ width: '100%', maxWidth: size.contentMax, alignSelf: 'center', paddingHorizontal: spacing.lg, gap: spacing.xs }}>
        <AppText variant="display" color={colors.hero.fg}>
          {title}
        </AppText>
        {/* A stroke of auto yellow under the question. */}
        <View style={{ width: size.iconXl, height: size.progress, borderRadius: radius.bar, backgroundColor: colors.accent }} />
        <AppText variant="small" color={colors.hero.muted}>
          {subtitle}
        </AppText>
      </View>
    </View>
  );
}
