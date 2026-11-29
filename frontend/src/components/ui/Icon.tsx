// One icon family (Material Design Icons), outline where it has one. No emoji, no mixed sets.
import MaterialCommunityIcons from '@expo/vector-icons/MaterialCommunityIcons';
import type { ComponentProps } from 'react';

import { size as sizes, useTheme } from '@/theme';
import type { Leg } from '@/types';

export type IconName = ComponentProps<typeof MaterialCommunityIcons>['name'];

export type Mode = Leg['mode'];

/** The six transport modes. "rickshaw" is the three-wheeled auto. */
export const MODE_ICONS: Record<Mode, IconName> = {
  walk: 'walk',
  bus: 'bus',
  metro: 'subway-variant',
  train: 'train',
  auto: 'rickshaw',
  cab: 'taxi',
};

export function Icon({ name, size = sizes.iconMd, color }: { name: IconName; size?: number; color?: string }) {
  const { colors } = useTheme();
  // Decorative: the text beside an icon says the same thing.
  return (
    <MaterialCommunityIcons
      name={name}
      size={size}
      color={color ?? colors.text}
      accessibilityElementsHidden
      importantForAccessibility="no"
      // the same for browsers
      aria-hidden
    />
  );
}
