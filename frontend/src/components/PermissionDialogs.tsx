// Explain first, then ask the system (location, microphone, notifications).
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { usePermission } from '@/hooks/usePermission';
import type { PermissionKind } from '@/utils/permissions';

import { AppText, Button, Card, Row, Sheet, Icon, type IconName } from './ui';

const ICONS: Record<PermissionKind, IconName> = {
  location: 'location',
  microphone: 'mic',
  notifications: 'notifications',
};

export function PermissionDialog({
  kind,
  visible,
  onAllow,
  onClose,
}: {
  kind: PermissionKind;
  visible: boolean;
  onAllow: () => void;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  return (
    <Sheet visible={visible} title={t(`permissions.${kind}.title`)} onClose={onClose}>
      <AppText>{t(`permissions.${kind}.body`)}</AppText>
      <Button label={t('common.allow')} onPress={onAllow} testID="permission-allow" />
      <Button label={t('common.notNow')} variant="text" onPress={onClose} testID="permission-later" />
    </Sheet>
  );
}

/** One permission as a row: what it is for, its state, and the button that fits the state. */
export function PermissionRow({ kind }: { kind: PermissionKind }) {
  const { t } = useTranslation();
  const { state, request, openSettings } = usePermission(kind);
  const [asking, setAsking] = useState(false);
  return (
    <Card testID={`permission-${kind}`}>
      <Row style={{ flexWrap: 'nowrap' }}>
        <Icon name={ICONS[kind]} />
        <AppText weight="semibold" style={{ flex: 1 }}>
          {t(`permissions.${kind}.title`)}
        </AppText>
        <Icon name={state === 'granted' ? 'checkmark-circle' : 'ellipse-outline'} />
        <AppText variant="small" muted>
          {state ? t(`permissions.status.${state}`) : t('common.loading')}
        </AppText>
      </Row>
      {state === 'undetermined' ? (
        <Button label={t('common.allow')} variant="secondary" onPress={() => setAsking(true)} />
      ) : null}
      {state === 'denied' && openSettings ? (
        <Button label={t('common.openSettings')} variant="secondary" onPress={openSettings} />
      ) : null}
      <PermissionDialog
        kind={kind}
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
