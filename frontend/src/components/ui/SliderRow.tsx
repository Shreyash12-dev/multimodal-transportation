// A labelled slider with its value.
import Slider from '@react-native-community/slider';
import { View } from 'react-native';

import { size, spacing, useTheme } from '@/theme';

import { Icon, type IconName } from './Icon';
import { AppText } from './Text';

export function SliderRow({
  label,
  valueText,
  value,
  onChange,
  icon,
  testID,
}: {
  label: string;
  /** The value as the user reads it, for example "25%". */
  valueText: string;
  /** 0 to 1. */
  value: number;
  onChange: (value: number) => void;
  icon: IconName;
  testID?: string;
}) {
  const { colors } = useTheme();
  return (
    <View>
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: spacing.sm }}>
        <Icon name={icon} size={size.iconSm} color={colors.primary} />
        <AppText weight="medium" style={{ flex: 1 }}>
          {label}
        </AppText>
        <AppText weight="semibold" numeric testID={testID ? `weight-${testID}` : undefined}>
          {valueText}
        </AppText>
      </View>
      <Slider
        testID={testID ? `slider-${testID}` : undefined}
        accessibilityLabel={`${label} ${valueText}`}
        style={{ width: '100%', height: size.touch }}
        minimumValue={0}
        maximumValue={1}
        step={0.01}
        value={value}
        // onValueChange also fires when the value is set from outside: ignore echoes of the current one.
        onValueChange={(next) => {
          if (Math.abs(next - value) >= 0.005) onChange(next);
        }}
        minimumTrackTintColor={colors.primary}
        maximumTrackTintColor={colors.controlBorder}
        thumbTintColor={colors.primary}
      />
    </View>
  );
}
