// Explain first, then ask the system (location, microphone, notifications).
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { usePermission } from '@/hooks/usePermission';
import { useTheme } from '@/theme';
import type { PermissionKind } from '@/utils/permissions';

import { AppText, BottomSheet, Button, Card, Icon, ListItem, type IconName } from './ui';

const ICONS: Record<PermissionKind, IconName> = {
  location: 'map-marker-outline',
  microphone: 'microphone-outline',
  notifications: 'bell-outline',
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
    <BottomSheet visible={visible} title={t(`permissions.${kind}.title`)} onClose={onClose}>
      <AppText>{t(`permissions.${kind}.body`)}</AppText>
      <Button label={t('common.allow')} variant="cta" onPress={onAllow} testID="permission-allow" />
      <Button label={t('common.notNow')} variant="ghost" onPress={onClose} testID="permission-later" />
    </BottomSheet>
  );
}

/** One permission as a card: what it is for, its state, and the button that fits the state. */
export function PermissionRow({ kind }: { kind: PermissionKind }) {
  const { t } = useTranslation();
  const { colors } = useTheme();
  const { state, request, openSettings } = usePermission(kind);
  const [asking, setAsking] = useState(false);
  return (
    <Card testID={`permission-${kind}`}>
      <ListItem
        icon={ICONS[kind]}
        title={t(`permissions.${kind}.title`)}
        subtitle={state ? t(`permissions.status.${state}`) : t('common.loading')}
        trailing={
          <Icon
            name={state === 'granted' ? 'check-circle-outline' : 'circle-outline'}
            color={state === 'granted' ? colors.primary : colors.textMuted}
          />
        }
      />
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
