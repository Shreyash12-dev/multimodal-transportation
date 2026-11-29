// One alert on the trip screen (S13): its type, the backend's message in the user's language, and what it
// suggests. Unknown types read "Alert"; unknown suggestions offer nothing.
import { useTranslation } from 'react-i18next';

import { usePrefs } from '@/store/prefs';
import type { Alert } from '@/types';
import { formatTime } from '@/utils/format';

import { AppText, Badge, Button, Card, Row } from './ui';

export const REBOOK = 'rebook';

export function AlertCard({
  alert,
  action,
}: {
  alert: Alert;
  /** "Find another route", on the newest alert that suggests it. */
  action?: { onPress: () => void; busy: boolean; disabled: boolean };
}) {
  const { t } = useTranslation();
  const lang = usePrefs((s) => s.language);
  const delay = alert.type === 'delay';
  return (
    <Card testID="alert-card">
      <Row style={{ justifyContent: 'space-between' }}>
        <Badge
          tone="medium"
          icon={delay ? 'clock-alert-outline' : 'alert-outline'}
          label={t(delay ? 'trip.types.delay' : 'trip.types.generic')}
        />
        {alert.created_at ? (
          <AppText variant="caption" muted numeric>
            {formatTime(alert.created_at, lang)}
          </AppText>
        ) : null}
      </Row>
      <AppText weight="medium" accessibilityLiveRegion="polite">
        {alert.message}
      </AppText>
      {action ? (
        <Button
          testID="alert-rebook"
          label={t('trip.findAnother')}
          icon="directions-fork"
          variant="cta"
          onPress={action.onPress}
          busy={action.busy}
          disabled={action.disabled}
        />
      ) : null}
    </Card>
  );
}
