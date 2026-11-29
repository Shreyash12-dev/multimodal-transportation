import { ActivityIndicator, View, type StyleProp, type ViewStyle } from 'react-native';

import { border, radius, size, spacing, useTheme } from '@/theme';

import { Icon, type IconName } from './Icon';
import { PressableScale } from './PressableScale';
import { AppText } from './Text';

/**
 * primary: rail green. cta: auto yellow, for the one main action of a screen. secondary: outlined.
 * ghost: text only. danger: destructive.
 */
export type ButtonVariant = 'primary' | 'cta' | 'secondary' | 'ghost' | 'danger';

export interface ButtonProps {
  label: string;
  onPress: () => void;
  variant?: ButtonVariant;
  icon?: IconName;
  disabled?: boolean;
  /** Loading: a spinner replaces the icon and the button cannot be pressed. */
  busy?: boolean;
  /** What a screen reader says when the label alone is not enough ("Show ticket, 10 Nov"). */
  accessibilityLabel?: string;
  testID?: string;
  style?: StyleProp<ViewStyle>;
}

export function Button({
  label,
  onPress,
  variant = 'primary',
  icon,
  disabled,
  busy,
  accessibilityLabel,
  testID,
  style,
}: ButtonProps) {
  const { colors } = useTheme();
  const look = {
    primary: { bg: colors.primary, fg: colors.onPrimary, edge: colors.primary },
    cta: { bg: colors.accent, fg: colors.onAccent, edge: colors.accent },
    secondary: { bg: colors.surface, fg: colors.primary, edge: colors.primary },
    ghost: { bg: 'transparent', fg: colors.primary, edge: 'transparent' },
    danger: { bg: colors.danger, fg: colors.onDanger, edge: colors.danger },
  }[variant];
  const off = Boolean(disabled || busy);
  // A disabled button turns quiet but stays readable.
  const bg = off && !busy ? colors.sunken : look.bg;
  const fg = off && !busy ? colors.textMuted : look.fg;
  const edge = off && !busy ? colors.sunken : look.edge;

  return (
    <PressableScale
      testID={testID}
      onPress={onPress}
      disabled={off}
      accessibilityRole="button"
      accessibilityLabel={accessibilityLabel ?? label}
      accessibilityState={{ disabled: off, busy: Boolean(busy) }}
      style={[
        {
          minHeight: variant === 'cta' ? size.button : size.touch,
          paddingHorizontal: spacing.lg,
          paddingVertical: spacing.sm,
          borderRadius: radius.control,
          borderWidth: border.strong,
          borderColor: edge,
          backgroundColor: bg,
          flexDirection: 'row',
          alignItems: 'center',
          justifyContent: 'center',
          gap: spacing.sm,
        },
        style,
      ]}
    >
      {busy ? <ActivityIndicator color={fg} /> : icon ? <Icon name={icon} color={fg} /> : null}
      <View style={{ flexShrink: 1 }}>
        <AppText weight="semibold" color={fg} center>
          {label}
        </AppText>
      </View>
    </PressableScale>
  );
}

export function IconButton({
  icon,
  label,
  onPress,
  variant = 'outline',
  disabled,
  testID,
}: {
  icon: IconName;
  /** Spoken by the screen reader. */
  label: string;
  onPress: () => void;
  variant?: 'outline' | 'plain';
  disabled?: boolean;
  testID?: string;
}) {
  const { colors } = useTheme();
  const outlined = variant === 'outline';
  return (
    <PressableScale
      testID={testID}
      onPress={onPress}
      disabled={disabled}
      accessibilityRole="button"
      accessibilityLabel={label}
      accessibilityState={{ disabled: Boolean(disabled) }}
      style={{
        width: size.touch,
        height: size.touch,
        borderRadius: radius.control,
        borderWidth: outlined ? border.thin : 0,
        borderColor: colors.controlBorder,
        backgroundColor: outlined ? colors.surface : 'transparent',
        alignItems: 'center',
        justifyContent: 'center',
      }}
    >
      <Icon name={icon} color={disabled ? colors.textMuted : colors.primary} />
    </PressableScale>
  );
}
