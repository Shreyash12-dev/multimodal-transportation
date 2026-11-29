// Log out on this phone: tokens, the user's saved defaults and the cached plan are removed.
import { usePlan } from './plan';
import { usePrefs } from './prefs';
import { useSession } from './session';

export async function signOut(): Promise<void> {
  usePlan.getState().reset();
  usePrefs.getState().resetUserDefaults();
  await useSession.getState().clear();
}
