// Flat cards with a 1 px edge. `raised` adds the single shadow level. With onPress the whole card is a button.
import type { ReactNode } from 'react';
import { View, type StyleProp, type ViewStyle } from 'react-native';

import { border, radius, spacing, useTheme } from '@/theme';

import { PressableScale } from './PressableScale';

export interface CardProps {
  children: ReactNode;
  raised?: boolean;
  /** Marks the chosen card. */
  selected?: boolean;
  onPress?: () => void;
  accessibilityLabel?: string;
  style?: StyleProp<ViewStyle>;
  testID?: string;
}

export function Card({ children, raised, selected, onPress, accessibilityLabel, style, testID }: CardProps) {
  const theme = useTheme();
  const base: StyleProp<ViewStyle> = [
    {
      backgroundColor: theme.colors.surface,
      borderRadius: radius.card,
      padding: spacing.lg,
      gap: spacing.md,
      borderWidth: selected ? border.focus : border.thin,
      borderColor: selected ? theme.colors.primary : theme.colors.border,
    },
    raised ? theme.raised : null,
    style,
  ];
  return onPress ? (
    <PressableScale
      testID={testID}
      onPress={onPress}
      accessibilityRole="button"
      accessibilityLabel={accessibilityLabel}
      accessibilityState={{ selected: Boolean(selected) }}
      style={base}
    >
      {children}
    </PressableScale>
  ) : (
    <View testID={testID} style={base}>
      {children}
    </View>
  );
}
