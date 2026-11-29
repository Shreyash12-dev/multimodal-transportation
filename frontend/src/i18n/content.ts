// Text shown in all three languages at once, whatever the app language is.
import type { City, Language } from '@/types';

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

/** The example requests of the Plan screen, for the city the user is in, one per language. */
export const CITY_EXAMPLES: Record<City, { language: Language; text: string }[]> = {
  pune: [
    { language: 'en', text: DEMO_SENTENCE },
    { language: 'hi', text: 'मेरे पास ₹100 हैं, सुबह 9 बजे तक कॉलेज पहुँचना है, ज़्यादा पैदल नहीं चलना' },
    { language: 'mr', text: 'माझ्याकडे ₹100 आहेत, सकाळी 9 पर्यंत कॉलेजला पोहोचायचे आहे, जास्त चालायचे नाही' },
  ],
  mumbai: [
    { language: 'en', text: 'I have Rs 100, need to reach Bandra Kurla Complex from Andheri by 10 AM' },
    { language: 'hi', text: 'मेरे पास ₹100 हैं, अंधेरी से बीकेसी सुबह 10 बजे तक पहुँचना है' },
    { language: 'mr', text: 'माझ्याकडे ₹100 आहेत, अंधेरीहून बीकेसीला सकाळी 10 पर्यंत पोहोचायचे आहे' },
  ],
  nashik: [
    { language: 'en', text: 'I need to go from CBS to Nashik Road station by 9 AM, under Rs 50' },
    { language: 'hi', text: 'सीबीएस से नासिक रोड स्टेशन सुबह 9 बजे तक पहुँचना है, ₹50 के अंदर' },
    { language: 'mr', text: 'सीबीएसहून नाशिक रोड स्टेशनला सकाळी 9 पर्यंत पोहोचायचे आहे, ₹50 च्या आत' },
  ],
};
