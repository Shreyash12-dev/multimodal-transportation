// Grey shapes where content will appear. They breathe slowly, or stand still with "reduce motion".
import { useEffect } from 'react';
import { useTranslation } from 'react-i18next';
import { View, type DimensionValue } from 'react-native';
import Animated, {
  cancelAnimation,
  useAnimatedStyle,
  useReducedMotion,
  useSharedValue,
  withRepeat,
  withTiming,
} from 'react-native-reanimated';

import { motion, radius, size, spacing, useTheme } from '@/theme';

import { Card } from './Card';

export function Skeleton({ width = '100%', height = size.iconMd }: { width?: DimensionValue; height?: number }) {
  const { colors } = useTheme();
  const reduced = useReducedMotion();
  const opacity = useSharedValue(1);

  useEffect(() => {
    if (!reduced) opacity.value = withRepeat(withTiming(0.45, { duration: motion.pulse }), -1, true);
    return () => cancelAnimation(opacity);
  }, [opacity, reduced]);

  const animated = useAnimatedStyle(() => ({ opacity: opacity.value }));
  return (
    <Animated.View
      style={[{ width, height, borderRadius: radius.control, backgroundColor: colors.sunken }, animated]}
    />
  );
}

/** A card of list rows still loading. */
export function SkeletonList({ rows = 3, testID }: { rows?: number; testID?: string }) {
  const { t } = useTranslation();
  return (
    <Card testID={testID}>
      <View accessible accessibilityLabel={t('common.loading')} accessibilityRole="progressbar" style={{ gap: spacing.lg }}>
        {Array.from({ length: rows }, (_, index) => (
          <View key={index} style={{ flexDirection: 'row', alignItems: 'center', gap: spacing.md }}>
            <Skeleton width={size.iconXl} height={size.iconXl} />
            <View style={{ flex: 1, gap: spacing.sm }}>
              <Skeleton width="70%" height={size.iconSm} />
              <Skeleton width="40%" height={spacing.md} />
            </View>
          </View>
        ))}
      </View>
    </Card>
  );
}
