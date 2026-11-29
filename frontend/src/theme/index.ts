// Colours, spacing and type. Text on its background meets WCAG AA (4.5:1) in both modes; a test checks it.
import { useColorScheme } from 'react-native';

const light = {
  background: '#F4F7F7',
  surface: '#FFFFFF',
  surfaceAlt: '#E8EFEF',
  text: '#10201F',
  textMuted: '#465857',
  border: '#7C9090',
  primary: '#0F5C63',
  onPrimary: '#FFFFFF',
  danger: '#9B1316',
  onDanger: '#FFFFFF',
  warningBg: '#FFF2C4',
  warningText: '#4D3900',
  warningBorder: '#C79A00',
  crowdLow: '#17611D',
  crowdMedium: '#7A4B00',
  crowdHigh: '#9B1316',
  scrim: 'rgba(0, 0, 0, 0.45)',
};

export type Colors = typeof light;

const dark: Colors = {
  background: '#0D1313',
  surface: '#162020',
  surfaceAlt: '#213030',
  text: '#EDF4F3',
  textMuted: '#B2C5C3',
  border: '#65807F',
  primary: '#67D3DC',
  onPrimary: '#002225',
  danger: '#FFA29C',
  onDanger: '#3D0002',
  warningBg: '#3A2E00',
  warningText: '#FFE38F',
  warningBorder: '#9A7D00',
  crowdLow: '#8FDC94',
  crowdMedium: '#F4C466',
  crowdHigh: '#FFA29C',
  scrim: 'rgba(0, 0, 0, 0.65)',
};

export const palettes = { light, dark };
export const spacing = { xs: 4, sm: 8, md: 16, lg: 24, xl: 32 } as const;
export const radius = { sm: 8, md: 12, lg: 20, pill: 999 } as const;
/** Smallest height and width of anything that can be touched. */
export const TOUCH = 48;
export const MAX_CONTENT_WIDTH = 640;

export const type = {
  title: { fontSize: 24, lineHeight: 34 },
  heading: { fontSize: 18, lineHeight: 28 },
  body: { fontSize: 16, lineHeight: 25 },
  small: { fontSize: 14, lineHeight: 22 },
} as const;

export function useTheme(): { colors: Colors; dark: boolean } {
  const scheme = useColorScheme();
  const isDark = scheme === 'dark';
  return { colors: isDark ? dark : light, dark: isDark };
}
