// Whether delay alerts can reach the phone while the app is closed, and the button that fits (S13, S16).
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { WEB_DEMO } from '@/api/config';
import { usePermission } from '@/hooks/usePermission';
import { usePushStatus } from '@/hooks/usePush';
import { pushSupport } from '@/utils/push';

import { FullVersionCard } from './FullVersionCard';
import { PermissionDialog } from './PermissionDialogs';
import { AppText, Button, Card, ListItem } from './ui';

const SUPPORT_TEXT = { web: 'push.web', 'expo-go': 'push.expoGo', ios: 'push.ios' } as const;

export function PushNotice() {
  return WEB_DEMO ? <FullVersionCard testID="push-notice" textKey="demo.alerts" /> : <PushState />;
}

function PushState() {
  const { t } = useTranslation();
  const support = pushSupport();
  const { state, request, openSettings } = usePermission('notifications');
  const result = usePushStatus();
  const [asking, setAsking] = useState(false);

  const message =
    support !== 'ok'
      ? SUPPORT_TEXT[support]
      : state === 'denied'
        ? 'push.denied'
        : state === 'undetermined'
          ? 'push.off'
          : result === 'registered'
            ? 'push.on'
            : result === 'unavailable'
              ? 'push.unavailable'
              : 'push.checking';

  return (
    <Card testID="push-notice">
      <ListItem
        icon={support === 'ok' && result === 'registered' ? 'bell-ring-outline' : 'bell-outline'}
        title={t('push.title')}
      />
      <AppText variant="small" muted testID="push-message">
        {t(message)}
      </AppText>
      {support === 'ok' && state === 'undetermined' ? (
        <Button testID="push-allow" label={t('push.allow')} variant="secondary" onPress={() => setAsking(true)} />
      ) : null}
      {support === 'ok' && state === 'denied' && openSettings ? (
        <Button label={t('common.openSettings')} variant="secondary" onPress={openSettings} />
      ) : null}
      <PermissionDialog
        kind="notifications"
        visible={asking}
        onClose={() => setAsking(false)}
        onAllow={() => {
          setAsking(false);
          void request();
        }}
      />
    </Card>
  );
}
