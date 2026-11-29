// A short confirmation that leaves by itself. showToast() from anywhere; <ToastHost/> once at the root.
import { useEffect } from 'react';
import { View } from 'react-native';
import Animated, { FadeInDown, FadeOut } from 'react-native-reanimated';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { create } from 'zustand';

import { border, motion, radius, size, spacing, useTheme } from '@/theme';

import { Icon, type IconName } from './Icon';
import { AppText } from './Text';

interface ToastMessage {
  id: number;
  text: string;
  icon: IconName;
}

const useToasts = create<{ toast: ToastMessage | null }>()(() => ({ toast: null }));
let nextId = 1;

export function showToast(text: string, icon: IconName = 'check-circle-outline'): void {
  useToasts.setState({ toast: { id: nextId++, text, icon } });
}

export function ToastHost() {
  const theme = useTheme();
  const insets = useSafeAreaInsets();
  const toast = useToasts((s) => s.toast);

  useEffect(() => {
    if (!toast) return undefined;
    const timer = setTimeout(() => useToasts.setState({ toast: null }), motion.toast);
    return () => clearTimeout(timer);
  }, [toast]);

  if (!toast) return null;
  return (
    <View
      pointerEvents="none"
      // At the top, where it covers neither the main button nor the tabs.
      style={{
        position: 'absolute',
        left: 0,
        right: 0,
        top: insets.top + spacing.lg,
        alignItems: 'center',
        paddingHorizontal: spacing.lg,
      }}
    >
      <Animated.View
        key={toast.id}
        entering={FadeInDown.duration(motion.base)}
        exiting={FadeOut.duration(motion.base)}
        testID="toast"
        accessibilityRole="alert"
        accessibilityLiveRegion="polite"
        style={[
          {
            maxWidth: size.contentMax,
            flexDirection: 'row',
            alignItems: 'center',
            gap: spacing.sm,
            backgroundColor: theme.colors.surface,
            borderColor: theme.colors.controlBorder,
            borderWidth: border.thin,
            borderRadius: radius.control,
            paddingHorizontal: spacing.lg,
            paddingVertical: spacing.md,
          },
          theme.raised,
        ]}
      >
        <Icon name={toast.icon} color={theme.colors.primary} />
        <AppText weight="medium" style={{ flexShrink: 1 }}>
          {toast.text}
        </AppText>
      </Animated.View>
    </View>
  );
}
