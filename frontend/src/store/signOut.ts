// Leaving an account on this phone. Log out removes the tokens and everything kept about the user; Delete my
// data also withdraws the consent, so the app starts again from the beginning.
import { unregisterPush } from '@/utils/push';

import { usePlan } from './plan';
import { usePrefs } from './prefs';
import { useSession } from './session';
import { useTrips } from './trips';

/** Everything of one user: the plan cache, saved defaults, tickets, alerts and feedback marks. */
export function clearUserData(): void {
  usePlan.getState().reset();
  usePrefs.getState().resetUserDefaults();
  useTrips.getState().reset();
}

export async function signOut(): Promise<void> {
  // Not waited for: logging out must work without a network.
  void unregisterPush();
  clearUserData();
  await useSession.getState().clear();
}

/** After DELETE /v1/me succeeded: nothing of the user stays on the phone. */
export async function eraseAfterDelete(): Promise<void> {
  usePrefs.getState().withdrawConsent();
  await signOut();
}
