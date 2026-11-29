// One to five stars. Filled and outlined stars differ in shape, and each button says its number.
import { View } from 'react-native';

import { size, spacing, useTheme } from '@/theme';

import { Icon } from './Icon';
import { PressableScale } from './PressableScale';

export function StarRating({
  value,
  onChange,
  labelFor,
  disabled,
}: {
  /** 0 = nothing chosen yet. */
  value: number;
  onChange: (stars: number) => void;
  /** What a screen reader says for the button of `stars`. */
  labelFor: (stars: number) => string;
  disabled?: boolean;
}) {
  const { colors } = useTheme();
  return (
    <View style={{ flexDirection: 'row', flexWrap: 'wrap', justifyContent: 'center', gap: spacing.xs }}>
      {[1, 2, 3, 4, 5].map((stars) => (
        <PressableScale
          key={stars}
          testID={`star-${stars}`}
          onPress={() => onChange(stars)}
          disabled={disabled}
          accessibilityRole="button"
          accessibilityLabel={labelFor(stars)}
          accessibilityState={{ selected: stars === value, disabled: Boolean(disabled) }}
          style={{ width: size.touch, height: size.touch, alignItems: 'center', justifyContent: 'center' }}
        >
          <Icon
            name={stars <= value ? 'star' : 'star-outline'}
            size={size.iconXl}
            color={stars <= value ? colors.primary : colors.textMuted}
          />
        </PressableScale>
      ))}
    </View>
  );
}
