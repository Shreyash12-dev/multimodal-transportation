// The design tokens (CLAUDE.md "Design rules"). Light or dark follows the phone.
import { useColorScheme, type ViewStyle } from 'react-native';

import { elevation } from './metrics';
import { badges, palettes, type Badges, type Colors } from './palette';

export * from './fonts';
export * from './metrics';
export * from './palette';

export interface Theme {
  colors: Colors;
  badges: Badges;
  dark: boolean;
  /** The one shadow, for what floats above the page. */
  raised: ViewStyle;
}

export function useTheme(): Theme {
  const dark = useColorScheme() === 'dark';
  const colors = palettes[dark ? 'dark' : 'light'];
  const { shadowOpacity, shadowRadius, offsetY, android } = elevation.raised;
  return {
    colors,
    badges: badges[dark ? 'dark' : 'light'],
    dark,
    raised: {
      shadowColor: colors.shadow,
      shadowOpacity,
      shadowRadius,
      shadowOffset: { width: 0, height: offsetY },
      elevation: android,
    },
  };
}
