// Where you are in a short series of pages.
import { View } from 'react-native';
import Animated, { useAnimatedStyle, withTiming } from 'react-native-reanimated';

import { motion, radius, size, spacing, useTheme } from '@/theme';

function Dot({ active }: { active: boolean }) {
  const { colors } = useTheme();
  const animated = useAnimatedStyle(() => ({
    width: withTiming(active ? size.dotActive : size.dot, { duration: motion.base }),
  }));
  return (
    <Animated.View
      style={[
        { height: size.dot, borderRadius: radius.bar, backgroundColor: active ? colors.primary : colors.controlBorder },
        animated,
      ]}
    />
  );
}

export function PageDots({ count, index, label }: { count: number; index: number; label: string }) {
  return (
    <View
      testID="page-dots"
      accessible
      accessibilityLabel={label}
      style={{ flexDirection: 'row', justifyContent: 'center', alignItems: 'center', gap: spacing.sm }}
    >
      {Array.from({ length: count }, (_, i) => (
        <Dot key={i} active={i === index} />
      ))}
    </View>
  );
}
