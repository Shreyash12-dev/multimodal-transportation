// Start and destination on one card, with the swap button (S05).
import { useTranslation } from 'react-i18next';
import { View } from 'react-native';

import { border, spacing, useTheme } from '@/theme';

import { Card, IconButton, ListItem } from './ui';

export function PlaceCard({
  from,
  to,
  onFrom,
  onTo,
  onSwap,
  canSwap,
  children,
}: {
  from: string;
  to: string;
  onFrom: () => void;
  onTo: () => void;
  onSwap: () => void;
  canSwap: boolean;
  /** Notes under the places (location off, and so on). */
  children?: React.ReactNode;
}) {
  const { t } = useTranslation();
  const { colors } = useTheme();
  return (
    <Card raised testID="place-card">
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: spacing.sm }}>
        <View style={{ flex: 1, minWidth: 0 }}>
          <ListItem
            testID="chip-origin"
            icon="crosshairs-gps"
            overline={t('plan.from')}
            title={from}
            onPress={onFrom}
            trailing={<View />}
          />
          <View style={{ height: border.thin, backgroundColor: colors.border, marginVertical: spacing.xs }} />
          <ListItem
            testID="chip-destination"
            icon="flag-checkered"
            iconColor={colors.secondary}
            overline={t('plan.to')}
            title={to}
            onPress={onTo}
            trailing={<View />}
          />
        </View>
        <IconButton icon="swap-vertical" label={t('plan.swap')} onPress={onSwap} disabled={!canSwap} testID="swap-places" />
      </View>
      {children}
    </Card>
  );
}
