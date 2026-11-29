import { Pressable, View } from 'react-native';

import { border, radius, size, spacing, useTheme } from '@/theme';

import { Icon, type IconName } from './Icon';
import { AppText } from './Text';

export interface Segment<T extends string> {
  value: T;
  label: string;
  icon?: IconName;
  disabled?: boolean;
}

export function SegmentedTabs<T extends string>({
  options,
  value,
  onChange,
}: {
  options: Segment<T>[];
  value: T;
  onChange: (value: T) => void;
}) {
  const { colors } = useTheme();
  return (
    <View
      accessibilityRole="tablist"
      style={{
        flexDirection: 'row',
        gap: spacing.xs,
        backgroundColor: colors.sunken,
        borderRadius: radius.card,
        padding: spacing.xs,
      }}
    >
      {options.map((option) => {
        const selected = option.value === value;
        const fg = selected ? colors.onPrimary : option.disabled ? colors.textMuted : colors.text;
        return (
          <Pressable
            key={option.value}
            testID={`segment-${option.value}`}
            onPress={() => onChange(option.value)}
            disabled={option.disabled}
            accessibilityRole="tab"
            accessibilityLabel={option.label}
            accessibilityState={{ selected, disabled: Boolean(option.disabled) }}
            style={{
              flex: 1,
              minWidth: 0,
              minHeight: size.touch,
              flexDirection: 'row',
              flexWrap: 'wrap',
              alignItems: 'center',
              alignContent: 'center',
              justifyContent: 'center',
              columnGap: spacing.xs,
              paddingHorizontal: spacing.xs,
              borderRadius: radius.control,
              borderWidth: border.thin,
              borderColor: selected ? colors.primary : 'transparent',
              backgroundColor: selected ? colors.primary : 'transparent',
            }}
          >
            {option.icon ? (
              <Icon name={option.disabled ? 'lock-outline' : option.icon} size={size.iconSm} color={fg} />
            ) : null}
            <AppText variant="small" weight="semibold" color={fg} center>
              {option.label}
            </AppText>
          </Pressable>
        );
      })}
    </View>
  );
}
