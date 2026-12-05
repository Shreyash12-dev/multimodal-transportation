// Cache storage (preferences, last results, recent places, tickets, alerts). MMKV in a development or
// store build; Expo Go has no MMKV native module, so it falls back to AsyncStorage (also used on web).
import AsyncStorage from '@react-native-async-storage/async-storage';
import { isRunningInExpoGo } from 'expo';
import { Platform } from 'react-native';

export interface KeyValueStore {
  getItem(key: string): Promise<string | null>;
  setItem(key: string, value: string): Promise<void>;
  removeItem(key: string): Promise<void>;
}

function mmkvStore(): KeyValueStore | null {
  if (Platform.OS === 'web' || isRunningInExpoGo()) return null;
  try {
    // Loaded lazily: importing the module throws where its native code is missing.
    // eslint-disable-next-line @typescript-eslint/no-require-imports
    const { createMMKV } = require('react-native-mmkv') as typeof import('react-native-mmkv');
    const mmkv = createMMKV({ id: 'travel-app' });
    return {
      getItem: async (key) => mmkv.getString(key) ?? null,
      setItem: async (key, value) => mmkv.set(key, value),
      removeItem: async (key) => {
        mmkv.remove(key);
      },
    };
  } catch {
    return null;
  }
}

/** The web demo's pages are rendered in Node at build time: there is no browser storage there to use. */
const prerendering: KeyValueStore | null =
  Platform.OS === 'web' && typeof window === 'undefined'
    ? { getItem: async () => null, setItem: async () => undefined, removeItem: async () => undefined }
    : null;

export const storage: KeyValueStore = prerendering ?? mmkvStore() ?? AsyncStorage;
