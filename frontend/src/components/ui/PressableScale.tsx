// Anything touchable: it shrinks a little while pressed. With "reduce motion" on it only dims.
import type { ReactNode } from 'react';
import { Pressable, StyleSheet, type PressableProps, type StyleProp, type ViewStyle } from 'react-native';
import Animated, { useAnimatedStyle, useReducedMotion, useSharedValue, withTiming } from 'react-native-reanimated';

import { motion } from '@/theme';

const AnimatedPressable = Animated.createAnimatedComponent(Pressable);

export interface PressableScaleProps extends Omit<PressableProps, 'style' | 'children'> {
  style?: StyleProp<ViewStyle>;
  children?: ReactNode;
}

export function PressableScale({ style, disabled, onPressIn, onPressOut, children, ...rest }: PressableScaleProps) {
  const reduced = useReducedMotion();
  const pressed = useSharedValue(0);
  // A disabled control's own dimming stays.
  const own = StyleSheet.flatten(style)?.opacity;
  const opacity = typeof own === 'number' ? own : 1;
  const animated = useAnimatedStyle(() => ({
    transform: [{ scale: reduced ? 1 : 1 - pressed.value * (1 - motion.pressScale) }],
    opacity: opacity * (1 - pressed.value * 0.15),
  }));

  return (
    <AnimatedPressable
      disabled={disabled}
      onPressIn={(event) => {
        pressed.value = withTiming(1, { duration: motion.fast });
        onPressIn?.(event);
      }}
      onPressOut={(event) => {
        pressed.value = withTiming(0, { duration: motion.fast });
        onPressOut?.(event);
      }}
      {...rest}
      style={[style, animated]}
    >
      {children}
    </AnimatedPressable>
  );
}
