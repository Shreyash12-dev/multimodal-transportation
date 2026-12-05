// The web demo's answer where a feature needs the live backend: said plainly, never shown as an error.
import { useTranslation } from 'react-i18next';

import { AppText, Card, ListItem } from './ui';

export type FullVersionText = 'demo.alerts' | 'demo.permissions' | 'demo.whatif';

export function FullVersionCard({ textKey, testID }: { textKey: FullVersionText; testID?: string }) {
  const { t } = useTranslation();
  return (
    <Card testID={testID}>
      <ListItem icon="information-outline" title={t('demo.fullVersion')} />
      <AppText variant="small" muted>
        {t(textKey)}
      </AppText>
    </Card>
  );
}
