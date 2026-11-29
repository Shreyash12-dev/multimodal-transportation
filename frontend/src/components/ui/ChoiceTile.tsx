// A large answer to tap: icon over text, two to a row. The chosen one gets a thick edge and a tick, so the
// choice does not rest on colour.
import { View } from 'react-native';

import { border, radius, size, spacing, useTheme, type BadgeTone } from '@/theme';

import { Icon, type IconName } from './Icon';
import { PressableScale } from './PressableScale';
import { AppText } from './Text';

export function ChoiceTile({
  label,
  icon,
  tone,
  selected,
  disabled,
  onPress,
  testID,
}: {
  label: string;
  icon: IconName;
  tone: BadgeTone;
  selected?: boolean;
  disabled?: boolean;
  onPress: () => void;
  testID?: string;
}) {
  const { colors, badges } = useTheme();
  const pair = badges[tone];
  return (
    <PressableScale
      testID={testID}
      onPress={onPress}
      disabled={disabled}
      accessibilityRole="button"
      accessibilityLabel={label}
      accessibilityState={{ selected: Boolean(selected), disabled: Boolean(disabled) }}
      style={{
        // Two to a row; one to a row when the text needs the width.
        flexGrow: 1,
        flexBasis: '45%',
        minHeight: size.tile,
        alignItems: 'center',
        justifyContent: 'center',
        gap: spacing.xs,
        padding: spacing.md,
        borderRadius: radius.card,
        borderWidth: selected ? border.rail : border.thin,
        borderColor: selected ? colors.primary : colors.controlBorder,
        backgroundColor: pair.bg,
      }}
    >
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: spacing.xs }}>
        <Icon name={icon} size={size.iconXl} color={pair.fg} />
        {selected ? <Icon name="check-circle" color={pair.fg} /> : null}
      </View>
      <AppText weight="semibold" color={pair.fg} center>
        {label}
      </AppText>
    </PressableScale>
  );
}
