// Mukta (Ek Type, SIL Open Font License): one family for Latin and Devanagari, in three weights.
import { Mukta_400Regular } from '@expo-google-fonts/mukta/400Regular';
import { Mukta_500Medium } from '@expo-google-fonts/mukta/500Medium';
import { Mukta_600SemiBold } from '@expo-google-fonts/mukta/600SemiBold';

export const FONT_FILES = { Mukta_400Regular, Mukta_500Medium, Mukta_600SemiBold };

export type Weight = 'regular' | 'medium' | 'semibold';

export const fontFamily: Record<Weight, keyof typeof FONT_FILES> = {
  regular: 'Mukta_400Regular',
  medium: 'Mukta_500Medium',
  semibold: 'Mukta_600SemiBold',
};

/**
 * Figures of equal width for times and prices, so columns line up. Mukta has them for Latin digits only;
 * Devanagari digits keep their own widths.
 */
export const tabularNums: { fontVariant: 'tabular-nums'[] } = { fontVariant: ['tabular-nums'] };
