// Text shown in all three languages at once, whatever the app language is.
import type { Language } from '@/types';

export const LANGUAGE_NAMES: Record<Language, string> = { en: 'English', hi: 'हिन्दी', mr: 'मराठी' };

/** The second line of each language button, in that language. */
export const LANGUAGE_HINTS: Record<Language, string> = {
  en: 'Continue in English',
  hi: 'हिन्दी में आगे बढ़ें',
  mr: 'मराठीत पुढे चला',
};

/** The words laid over every ticket, shown in English whatever the app language is. */
export const DEMO_WATERMARK = 'DEMO TICKET';

/** The acceptance demo sentence (CLAUDE.md) and its Hindi and Marathi forms. */
export const DEMO_SENTENCE =
  "I have Rs 100, need to reach college by 9 AM, and don't want to walk much";

export const EXAMPLE_PROMPTS: { language: Language; text: string }[] = [
  { language: 'en', text: DEMO_SENTENCE },
  { language: 'hi', text: 'मेरे पास ₹100 हैं, सुबह 9 बजे तक कॉलेज पहुँचना है, ज़्यादा पैदल नहीं चलना' },
  { language: 'mr', text: 'माझ्याकडे ₹100 आहेत, सकाळी 9 पर्यंत कॉलेजला पोहोचायचे आहे, जास्त चालायचे नाही' },
];
