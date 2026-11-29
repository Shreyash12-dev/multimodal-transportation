// Every string lives in en/hi/mr.json (Frontend Guide §9). The language follows the prefs store.
import i18n from 'i18next';
import { initReactI18next } from 'react-i18next';

import { usePrefs } from '@/store/prefs';

import en from './en.json';
import hi from './hi.json';
import mr from './mr.json';

export const resources = {
  en: { translation: en },
  hi: { translation: hi },
  mr: { translation: mr },
} as const;

// The default instance's own methods; i18next's named exports of the same name are not wanted here.
// eslint-disable-next-line import/no-named-as-default-member
void i18n.use(initReactI18next).init({
  resources,
  lng: usePrefs.getState().language,
  fallbackLng: 'en',
  interpolation: { escapeValue: false },
  initAsync: false,
});

usePrefs.subscribe((state) => {
  // eslint-disable-next-line import/no-named-as-default-member
  if (state.language !== i18n.language) void i18n.changeLanguage(state.language);
});

export default i18n;
