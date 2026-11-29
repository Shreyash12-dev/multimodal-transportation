// The order of the first run: consent (S01), language (S02), login (S03), preferences (S04), then the app.
export interface EntryState {
  consentAt: string | null;
  languageChosen: boolean;
  userId: string | null;
  setupUserId: string | null;
}

export type EntryRoute = '/onboarding' | '/language' | '/login' | '/setup' | '/plan';

export function entryRoute({ consentAt, languageChosen, userId, setupUserId }: EntryState): EntryRoute {
  if (!consentAt) return '/onboarding';
  if (!languageChosen) return '/language';
  if (!userId) return '/login';
  return setupUserId === userId ? '/plan' : '/setup';
}
