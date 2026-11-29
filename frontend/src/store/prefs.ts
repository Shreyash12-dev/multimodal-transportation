// Language and saved defaults. A local copy of GET/PUT /v1/me/preferences plus what only this phone needs
// (consent, whether the first-run screens were seen).
import { create } from 'zustand';
import { createJSONStorage, persist } from 'zustand/middleware';

import type { Language, NightMode, Preferences, Weights } from '@/types';
import { storage } from '@/utils/storage';
import { formatDistance, type DistanceUnits } from '@/utils/format';
import { DEFAULT_WEIGHTS } from '@/utils/weights';

export const DEFAULT_MAX_WALK_M = 800;

interface PrefsState {
  hydrated: boolean;
  language: Language;
  weights: Weights;
  maxWalkM: number;
  nightMode: NightMode;
  voiceReplies: boolean;
  /** How distances are shown. Belongs to the phone: the account has no such setting. */
  units: DistanceUnits;
  /** When the consent text on onboarding was accepted (ISO time); null = not yet. */
  consentAt: string | null;
  languageChosen: boolean;
  /** The user who finished preference setup on this phone. */
  setupUserId: string | null;
  setLanguage: (language: Language) => void;
  acceptConsent: (at: string) => void;
  /** Delete my data: consent has to be given again. */
  withdrawConsent: () => void;
  setUnits: (units: DistanceUnits) => void;
  /** A change made on the Profile screen, before the server has confirmed it. */
  edit: (change: Partial<Pick<PrefsState, 'weights' | 'maxWalkM' | 'nightMode' | 'voiceReplies'>>) => void;
  finishSetup: (userId: string) => void;
  applyServer: (preferences: Preferences) => void;
  /** Log out: forget the user's saved defaults; language and consent belong to the phone. */
  resetUserDefaults: () => void;
}

const USER_DEFAULTS = {
  weights: DEFAULT_WEIGHTS,
  maxWalkM: DEFAULT_MAX_WALK_M,
  nightMode: 'auto' as NightMode,
  voiceReplies: false,
};

export const usePrefs = create<PrefsState>()(
  persist(
    (set) => ({
      hydrated: false,
      language: 'en',
      ...USER_DEFAULTS,
      units: 'metric',
      consentAt: null,
      languageChosen: false,
      setupUserId: null,
      setLanguage: (language) => set({ language, languageChosen: true }),
      acceptConsent: (consentAt) => set({ consentAt }),
      withdrawConsent: () => set({ consentAt: null, setupUserId: null }),
      setUnits: (units) => set({ units }),
      edit: (change) => set(change),
      finishSetup: (setupUserId) => set({ setupUserId }),
      // The language chosen on this phone wins over the server copy: S02 comes before login.
      applyServer: (p) =>
        set({
          weights: p.weights,
          maxWalkM: p.max_walk_m ?? DEFAULT_MAX_WALK_M,
          nightMode: p.night_mode ?? 'auto',
          voiceReplies: p.voice_replies ?? false,
        }),
      resetUserDefaults: () => set(USER_DEFAULTS),
    }),
    {
      name: 'travel.prefs',
      version: 1,
      storage: createJSONStorage(() => storage),
      partialize: (s) => ({
        language: s.language,
        weights: s.weights,
        maxWalkM: s.maxWalkM,
        nightMode: s.nightMode,
        voiceReplies: s.voiceReplies,
        units: s.units,
        consentAt: s.consentAt,
        languageChosen: s.languageChosen,
        setupUserId: s.setupUserId,
      }),
      onRehydrateStorage: () => () => usePrefs.setState({ hydrated: true }),
    },
  ),
);

/** A distance in the user's language and units. */
export function useDistance(): (metres: number) => string {
  const language = usePrefs((s) => s.language);
  const units = usePrefs((s) => s.units);
  return (metres) => formatDistance(metres, language, units);
}
