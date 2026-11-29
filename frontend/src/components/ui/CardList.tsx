// A long list of cards that stays smooth: only the visible rows exist (FlashList). Pull down to refresh.
import { FlashList } from '@shopify/flash-list';
import type { ReactElement } from 'react';
import { RefreshControl, View } from 'react-native';

import { spacing, useTheme } from '@/theme';

export interface CardListProps<T> {
  data: readonly T[];
  keyOf: (item: T) => string;
  renderCard: (item: T) => ReactElement;
  /** Scrolls with the list, above the first card. */
  header?: ReactElement;
  /** Shown instead of cards when there are none. */
  empty?: ReactElement;
  refreshing?: boolean;
  onRefresh?: () => void;
  testID?: string;
}

export function CardList<T>({
  data,
  keyOf,
  renderCard,
  header,
  empty,
  refreshing = false,
  onRefresh,
  testID,
}: CardListProps<T>) {
  const { colors } = useTheme();
  const cell = { paddingHorizontal: spacing.lg, paddingBottom: spacing.md };
  return (
    <FlashList
      testID={testID}
      data={data}
      keyExtractor={keyOf}
      renderItem={({ item }) => <View style={cell}>{renderCard(item)}</View>}
      ListHeaderComponent={
        header ? <View style={{ padding: spacing.lg, gap: spacing.lg }}>{header}</View> : null
      }
      ListEmptyComponent={empty ? <View style={cell}>{empty}</View> : null}
      contentContainerStyle={{ paddingBottom: spacing.lg }}
      keyboardShouldPersistTaps="handled"
      refreshControl={
        onRefresh ? (
          <RefreshControl
            refreshing={refreshing}
            onRefresh={onRefresh}
            tintColor={colors.primary}
            colors={[colors.primary]}
          />
        ) : undefined
      }
    />
  );
}
