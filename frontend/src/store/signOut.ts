// Leaving an account on this phone. Log out revokes the refresh token and removes the tokens and everything
// kept about the user; Delete my data also withdraws the consent, so the app starts again from the beginning.
import { revokeToken } from '@/api/auth';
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

async function forgetPhone(): Promise<void> {
  // Not waited for: logging out must work without a network.
  void unregisterPush();
  clearUserData();
  await useSession.getState().clear();
}

export async function signOut(): Promise<void> {
  const token = useSession.getState().session?.refreshToken;
  // Best effort, and not waited for: without a network the token simply expires on its own.
  if (token) void revokeToken(token).catch(() => undefined);
  await forgetPhone();
}

/** After DELETE /v1/me succeeded: nothing of the user stays on the phone (the server has no token left). */
export async function eraseAfterDelete(): Promise<void> {
  usePrefs.getState().withdrawConsent();
  await forgetPhone();
}
