// Placeholder for S16 (Phase 14), with Log out and which server the app talks to.
import { useTranslation } from 'react-i18next';

import { API_BASE_URL, USE_MOCKS } from '@/api/config';
import { EmptyOrErrorState } from '@/components/EmptyOrErrorState';
import { AppText, Button, Header, Screen, Tag } from '@/components/ui';
import { signOut } from '@/store/signOut';
import { useSession } from '@/store/session';

export default function Profile() {
  const { t } = useTranslation();
  const demo = useSession((s) => s.session?.demo);
  return (
    <Screen testID="profile" header={<Header title={t('profile.title')} />}>
      {demo ? <Tag label={t('profile.demoAccount')} icon="cellphone-message" /> : null}
      <EmptyOrErrorState illustration="settings" title={t('profile.emptyTitle')} message={t('profile.soon')} />
      <AppText variant="small" muted testID="server-url">
        {USE_MOCKS ? t('profile.mock') : t('profile.server', { url: API_BASE_URL })}
      </AppText>
      <Button label={t('profile.logout')} icon="logout" variant="secondary" onPress={() => void signOut()} testID="logout" />
    </Screen>
  );
}
