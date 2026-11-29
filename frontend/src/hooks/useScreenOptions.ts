// Stack screens draw their own header (components/ui/Header) and move gently, or not at all when the phone
// asks for reduced motion.
import { useReducedMotion } from 'react-native-reanimated';

import { motion, useTheme } from '@/theme';

export function useScreenOptions(animation: 'fade' | 'slide_from_right') {
  const reduced = useReducedMotion();
  const { colors } = useTheme();
  return {
    headerShown: false,
    animation: reduced ? ('none' as const) : animation,
    animationDuration: motion.base,
    contentStyle: { backgroundColor: colors.background },
  };
}
