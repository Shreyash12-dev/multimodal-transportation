// A small choice or editable value. Rounded corners like every control, not a pill. Long text wraps.
import { View } from 'react-native';

import { border, radius, size, spacing, useTheme } from '@/theme';

import { Icon, type IconName } from './Icon';
import { PressableScale } from './PressableScale';
import { AppText } from './Text';

export interface ChipProps {
  label: string;
  onPress?: () => void;
  selected?: boolean;
  icon?: IconName;
  disabled?: boolean;
  /** Fill the row, text from the left: used for long example sentences. */
  block?: boolean;
  testID?: string;
  accessibilityLabel?: string;
}

export function Chip({ label, onPress, selected, icon, disabled, block, testID, accessibilityLabel }: ChipProps) {
  const { colors } = useTheme();
  const fg = selected ? colors.onPrimary : colors.text;
  const style = {
    minHeight: size.chip,
    maxWidth: '100%' as const,
    alignSelf: block ? ('stretch' as const) : undefined,
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.xs,
    borderRadius: radius.control,
    borderWidth: border.thin,
    borderColor: selected ? colors.primary : colors.controlBorder,
    backgroundColor: selected ? colors.primary : colors.surface,
    flexDirection: 'row' as const,
    alignItems: 'center' as const,
    gap: spacing.sm,
    opacity: disabled ? 0.5 : 1,
  };
  const content = (
    <>
      {selected ? <Icon name="check" size={size.iconSm} color={fg} /> : null}
      {icon && !selected ? <Icon name={icon} size={size.iconSm} color={onPress ? colors.primary : fg} /> : null}
      <View style={{ flexShrink: 1 }}>
        <AppText variant="small" weight="medium" color={fg} numeric>
          {label}
        </AppText>
      </View>
    </>
  );
  return onPress ? (
    <PressableScale
      testID={testID}
      onPress={onPress}
      disabled={disabled}
      accessibilityRole="button"
      accessibilityLabel={accessibilityLabel ?? label}
      accessibilityState={{ selected: Boolean(selected), disabled: Boolean(disabled) }}
      style={style}
    >
      {content}
    </PressableScale>
  ) : (
    <View testID={testID} accessible accessibilityLabel={accessibilityLabel ?? label} style={style}>
      {content}
    </View>
  );
}
