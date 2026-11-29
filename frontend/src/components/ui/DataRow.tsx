// A name and its value on one line; long text wraps onto the next. A screen reader hears them together.
import type { ReactNode } from 'react';
import { View } from 'react-native';

import { spacing } from '@/theme';

import { AppText } from './Text';

export function DataRow({
  label,
  value,
  children,
  testID,
}: {
  label: string;
  value?: string;
  /** Tags or badges that qualify the value. */
  children?: ReactNode;
  testID?: string;
}) {
  return (
    <View
      testID={testID}
      style={{ flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', columnGap: spacing.md, rowGap: spacing.xs }}
    >
      <AppText variant="small" muted style={{ flexGrow: 1, flexShrink: 1 }}>
        {label}
      </AppText>
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: spacing.sm, maxWidth: '100%' }}>
        {value ? (
          <AppText weight="medium" numeric style={{ flexShrink: 1 }} accessibilityLabel={`${label}: ${value}`}>
            {value}
          </AppText>
        ) : null}
        {children}
      </View>
    </View>
  );
}
