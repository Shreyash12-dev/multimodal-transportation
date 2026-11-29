// Noto Sans for Latin text and Noto Sans Devanagari for Hindi and Marathi (SIL Open Font License).
import { NotoSans_400Regular } from '@expo-google-fonts/noto-sans/400Regular';
import { NotoSans_600SemiBold } from '@expo-google-fonts/noto-sans/600SemiBold';
import { NotoSans_700Bold } from '@expo-google-fonts/noto-sans/700Bold';
import { NotoSansDevanagari_400Regular } from '@expo-google-fonts/noto-sans-devanagari/400Regular';
import { NotoSansDevanagari_600SemiBold } from '@expo-google-fonts/noto-sans-devanagari/600SemiBold';
import { NotoSansDevanagari_700Bold } from '@expo-google-fonts/noto-sans-devanagari/700Bold';

export const FONT_FILES = {
  NotoSans_400Regular,
  NotoSans_600SemiBold,
  NotoSans_700Bold,
  NotoSansDevanagari_400Regular,
  NotoSansDevanagari_600SemiBold,
  NotoSansDevanagari_700Bold,
};

export type Weight = 'regular' | 'semibold' | 'bold';

const SUFFIX: Record<Weight, string> = {
  regular: '400Regular',
  semibold: '600SemiBold',
  bold: '700Bold',
};

const DEVANAGARI = /[ऀ-ॿ]/;

/** Devanagari text gets the Devanagari face whatever the app language is (S02 shows all three). */
export function fontFamily(text: string, weight: Weight): string {
  return `${DEVANAGARI.test(text) ? 'NotoSansDevanagari' : 'NotoSans'}_${SUFFIX[weight]}`;
}
