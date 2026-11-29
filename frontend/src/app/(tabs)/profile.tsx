// Placeholder for S16 (Phase 14), with Log out and which server the app talks to.
import { useTranslation } from 'react-i18next';

import { API_BASE_URL, USE_MOCKS } from '@/api/config';
import { EmptyOrErrorState } from '@/components/EmptyOrErrorState';
import { EstimateTag } from '@/components/EstimateTag';
import { AppText, Button, Screen } from '@/components/ui';
import { signOut } from '@/store/signOut';
import { useSession } from '@/store/session';

export default function Profile() {
  const { t } = useTranslation();
  const demo = useSession((s) => s.session?.demo);
  return (
    <Screen testID="profile" edges={['top', 'left', 'right']}>
      <AppText variant="title">{t('profile.title')}</AppText>
      {demo ? <EstimateTag label={t('profile.demoAccount')} /> : null}
      <EmptyOrErrorState icon="settings" title={t('profile.soon')} />
      <AppText variant="small" muted testID="server-url">
        {USE_MOCKS ? t('profile.mock') : t('profile.server', { url: API_BASE_URL })}
      </AppText>
      <Button label={t('profile.logout')} variant="secondary" onPress={() => void signOut()} testID="logout" />
    </Screen>
  );
}
