// "/" sends the user to the first step they have not done yet.
import { Redirect } from 'expo-router';

import { entryRoute } from '@/utils/entry';
import { usePrefs } from '@/store/prefs';
import { useSession } from '@/store/session';

export default function Entry() {
  const userId = useSession((s) => s.session?.userId ?? null);
  const { consentAt, languageChosen, setupUserId } = usePrefs();
  return <Redirect href={entryRoute({ consentAt, languageChosen, userId, setupUserId })} />;
}
