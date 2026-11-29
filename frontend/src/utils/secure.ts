// Tokens live in the phone's secure store (Keychain / Keystore).
import * as SecureStore from 'expo-secure-store';

export const secure = {
  get: (key: string): Promise<string | null> => SecureStore.getItemAsync(key),
  set: (key: string, value: string): Promise<void> => SecureStore.setItemAsync(key, value),
  remove: (key: string): Promise<void> => SecureStore.deleteItemAsync(key),
};
