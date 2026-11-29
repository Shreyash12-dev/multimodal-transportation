// The design system's building blocks: text, buttons, chips, fields, sheets and screens.
import Ionicons from '@expo/vector-icons/Ionicons';
import { Children, type ComponentProps, type ReactNode } from 'react';
import {
  ActivityIndicator,
  KeyboardAvoidingView,
  Modal,
  Platform,
  Pressable,
  ScrollView,
  Text,
  TextInput,
  View,
  type StyleProp,
  type TextInputProps,
  type TextProps,
  type ViewStyle,
} from 'react-native';
import { useTranslation } from 'react-i18next';
import { SafeAreaView, useSafeAreaInsets, type Edge } from 'react-native-safe-area-context';

import { fontFamily, type Weight } from '@/theme/fonts';
import { MAX_CONTENT_WIDTH, radius, spacing, TOUCH, type, useTheme } from '@/theme';

export type IconName = ComponentProps<typeof Ionicons>['name'];

export function Icon({ name, size = 20, color }: { name: IconName; size?: number; color?: string }) {
  const { colors } = useTheme();
  // Decorative: the text beside an icon says the same thing.
  return (
    <Ionicons
      name={name}
      size={size}
      color={color ?? colors.text}
      accessibilityElementsHidden
      importantForAccessibility="no"
    />
  );
}

export interface AppTextProps extends TextProps {
  variant?: keyof typeof type;
  weight?: Weight;
  muted?: boolean;
  color?: string;
  center?: boolean;
}

export function AppText({ variant = 'body', weight, muted, color, center, style, children, ...rest }: AppTextProps) {
  const { colors } = useTheme();
  const plain = Children.toArray(children)
    .filter((c) => typeof c === 'string' || typeof c === 'number')
    .join('');
  const heavy = weight ?? (variant === 'title' ? 'bold' : variant === 'heading' ? 'semibold' : 'regular');
  return (
    <Text
      accessibilityRole={variant === 'title' || variant === 'heading' ? 'header' : undefined}
      {...rest}
      style={[
        type[variant],
        {
          fontFamily: fontFamily(plain, heavy),
          color: color ?? (muted ? colors.textMuted : colors.text),
          textAlign: center ? 'center' : undefined,
        },
        style,
      ]}
    >
      {children}
    </Text>
  );
}

export interface ButtonProps {
  label: string;
  onPress: () => void;
  variant?: 'primary' | 'secondary' | 'danger' | 'text';
  icon?: IconName;
  disabled?: boolean;
  busy?: boolean;
  testID?: string;
  style?: StyleProp<ViewStyle>;
}

export function Button({ label, onPress, variant = 'primary', icon, disabled, busy, testID, style }: ButtonProps) {
  const { colors } = useTheme();
  const filled = variant === 'primary' || variant === 'danger';
  const background = variant === 'primary' ? colors.primary : variant === 'danger' ? colors.danger : 'transparent';
  const foreground =
    variant === 'primary' ? colors.onPrimary : variant === 'danger' ? colors.onDanger : colors.primary;
  const off = disabled || busy;
  return (
    <Pressable
      testID={testID}
      onPress={onPress}
      disabled={off}
      accessibilityRole="button"
      accessibilityLabel={label}
      accessibilityState={{ disabled: Boolean(off), busy: Boolean(busy) }}
      style={({ pressed }) => [
        {
          minHeight: TOUCH,
          paddingHorizontal: spacing.md,
          paddingVertical: spacing.sm,
          borderRadius: radius.md,
          backgroundColor: background,
          borderWidth: variant === 'secondary' ? 1.5 : 0,
          borderColor: colors.primary,
          flexDirection: 'row',
          alignItems: 'center',
          justifyContent: 'center',
          gap: spacing.sm,
          opacity: off ? 0.5 : pressed ? 0.8 : 1,
        },
        style,
      ]}
    >
      {busy ? (
        <ActivityIndicator color={filled ? foreground : colors.primary} />
      ) : icon ? (
        <Icon name={icon} color={foreground} />
      ) : null}
      <AppText weight="semibold" color={foreground} center style={{ flexShrink: 1 }}>
        {label}
      </AppText>
    </Pressable>
  );
}

export interface ChipProps {
  label: string;
  onPress?: () => void;
  selected?: boolean;
  icon?: IconName;
  disabled?: boolean;
  testID?: string;
  accessibilityLabel?: string;
}

export function Chip({ label, onPress, selected, icon, disabled, testID, accessibilityLabel }: ChipProps) {
  const { colors } = useTheme();
  const foreground = selected ? colors.onPrimary : colors.text;
  return (
    <Pressable
      testID={testID}
      onPress={onPress}
      disabled={disabled || !onPress}
      accessibilityRole={onPress ? 'button' : 'text'}
      accessibilityLabel={accessibilityLabel ?? label}
      accessibilityState={{ selected: Boolean(selected), disabled: Boolean(disabled) }}
      style={({ pressed }) => ({
        minHeight: onPress ? TOUCH : 32,
        maxWidth: '100%',
        paddingHorizontal: spacing.md,
        borderRadius: radius.pill,
        borderWidth: 1,
        borderColor: selected ? colors.primary : colors.border,
        backgroundColor: selected ? colors.primary : colors.surface,
        flexDirection: 'row',
        alignItems: 'center',
        gap: spacing.xs,
        opacity: disabled ? 0.5 : pressed ? 0.8 : 1,
      })}
    >
      {icon ? <Icon name={icon} size={18} color={foreground} /> : null}
      <AppText variant="small" weight="semibold" color={foreground} style={{ flexShrink: 1 }}>
        {label}
      </AppText>
    </Pressable>
  );
}

export function Row({ children, style }: { children: ReactNode; style?: StyleProp<ViewStyle> }) {
  return (
    <View style={[{ flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: spacing.sm }, style]}>
      {children}
    </View>
  );
}

export function Card({ children, style, testID }: { children: ReactNode; style?: StyleProp<ViewStyle>; testID?: string }) {
  const { colors } = useTheme();
  return (
    <View
      testID={testID}
      style={[
        {
          backgroundColor: colors.surface,
          borderRadius: radius.lg,
          padding: spacing.md,
          gap: spacing.sm,
          borderWidth: 1,
          borderColor: colors.surfaceAlt,
        },
        style,
      ]}
    >
      {children}
    </View>
  );
}

export function Field({ label, error, style, ...input }: TextInputProps & { label: string; error?: string | null }) {
  const { colors } = useTheme();
  return (
    <View style={{ gap: spacing.xs }}>
      <AppText variant="small" weight="semibold">
        {label}
      </AppText>
      <TextInput
        accessibilityLabel={label}
        placeholderTextColor={colors.textMuted}
        {...input}
        style={[
          type.body,
          {
            minHeight: TOUCH,
            borderWidth: 1.5,
            borderColor: error ? colors.danger : colors.border,
            borderRadius: radius.md,
            paddingHorizontal: spacing.md,
            paddingVertical: spacing.sm,
            color: colors.text,
            backgroundColor: colors.surface,
            fontFamily: fontFamily(`${input.value ?? ''}${input.placeholder ?? ''}`, 'regular'),
          },
          style,
        ]}
      />
      {error ? (
        <AppText variant="small" color={colors.danger} accessibilityLiveRegion="polite">
          {error}
        </AppText>
      ) : null}
    </View>
  );
}

export interface Segment<T extends string> {
  value: T;
  label: string;
  icon?: IconName;
  disabled?: boolean;
}

export function Segmented<T extends string>({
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
      style={{ flexDirection: 'row', backgroundColor: colors.surfaceAlt, borderRadius: radius.md, padding: spacing.xs }}
    >
      {options.map((option) => {
        const selected = option.value === value;
        const foreground = selected ? colors.onPrimary : colors.text;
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
              minHeight: TOUCH,
              flexDirection: 'row',
              alignItems: 'center',
              justifyContent: 'center',
              gap: spacing.xs,
              borderRadius: radius.sm,
              backgroundColor: selected ? colors.primary : 'transparent',
              opacity: option.disabled ? 0.45 : 1,
            }}
          >
            {option.icon ? <Icon name={option.icon} size={18} color={foreground} /> : null}
            <AppText variant="small" weight="semibold" color={foreground}>
              {option.label}
            </AppText>
          </Pressable>
        );
      })}
    </View>
  );
}

export function Sheet({
  visible,
  title,
  onClose,
  children,
}: {
  visible: boolean;
  title: string;
  onClose: () => void;
  children: ReactNode;
}) {
  const { colors } = useTheme();
  const { t } = useTranslation();
  const insets = useSafeAreaInsets();
  return (
    <Modal visible={visible} transparent animationType="slide" onRequestClose={onClose}>
      <KeyboardAvoidingView
        behavior={Platform.OS === 'ios' ? 'padding' : 'height'}
        style={{ flex: 1, justifyContent: 'flex-end', backgroundColor: colors.scrim }}
      >
        <Pressable
          style={{ flex: 1 }}
          onPress={onClose}
          accessibilityRole="button"
          accessibilityLabel={t('common.close')}
        />
        <View
          accessibilityViewIsModal
          style={{
            maxHeight: '88%',
            width: '100%',
            maxWidth: MAX_CONTENT_WIDTH,
            alignSelf: 'center',
            backgroundColor: colors.background,
            borderTopLeftRadius: radius.lg,
            borderTopRightRadius: radius.lg,
            paddingBottom: insets.bottom,
          }}
        >
          <Row style={{ justifyContent: 'space-between', paddingHorizontal: spacing.md, paddingTop: spacing.sm }}>
            <AppText variant="heading" style={{ flexShrink: 1 }}>
              {title}
            </AppText>
            <Pressable
              onPress={onClose}
              accessibilityRole="button"
              accessibilityLabel={t('common.close')}
              style={{ width: TOUCH, height: TOUCH, alignItems: 'center', justifyContent: 'center' }}
            >
              <Icon name="close" size={24} />
            </Pressable>
          </Row>
          <ScrollView
            keyboardShouldPersistTaps="handled"
            contentContainerStyle={{ padding: spacing.md, gap: spacing.md }}
          >
            {children}
          </ScrollView>
        </View>
      </KeyboardAvoidingView>
    </Modal>
  );
}

export function Screen({
  children,
  edges = ['bottom', 'left', 'right'],
  footer,
  testID,
}: {
  children: ReactNode;
  /** Screens without a navigation header add 'top'. */
  edges?: Edge[];
  footer?: ReactNode;
  testID?: string;
}) {
  const { colors } = useTheme();
  const column = { width: '100%' as const, maxWidth: MAX_CONTENT_WIDTH, alignSelf: 'center' as const };
  return (
    <SafeAreaView testID={testID} edges={edges} style={{ flex: 1, backgroundColor: colors.background }}>
      <KeyboardAvoidingView behavior={Platform.OS === 'ios' ? 'padding' : undefined} style={{ flex: 1 }}>
        <ScrollView
          keyboardShouldPersistTaps="handled"
          contentContainerStyle={[column, { padding: spacing.md, gap: spacing.md, flexGrow: 1 }]}
        >
          {children}
        </ScrollView>
        {footer ? <View style={[column, { padding: spacing.md, gap: spacing.sm }]}>{footer}</View> : null}
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

export function Stepper({
  label,
  valueText,
  onMinus,
  onPlus,
}: {
  label: string;
  valueText: string;
  onMinus: () => void;
  onPlus: () => void;
}) {
  const { t } = useTranslation();
  return (
    <Row style={{ justifyContent: 'space-between', flexWrap: 'nowrap' }}>
      <AppText weight="semibold" style={{ flex: 1 }}>
        {label}
      </AppText>
      <IconButton
        icon="remove"
        label={t('common.decrease', { label })}
        onPress={onMinus}
        testID="stepper-minus"
      />
      <AppText
        accessibilityLabel={`${label}: ${valueText}`}
        accessibilityLiveRegion="polite"
        center
        style={{ minWidth: 76 }}
      >
        {valueText}
      </AppText>
      <IconButton icon="add" label={t('common.increase', { label })} onPress={onPlus} testID="stepper-plus" />
    </Row>
  );
}

export function IconButton({
  icon,
  label,
  onPress,
  testID,
}: {
  icon: IconName;
  /** Spoken by the screen reader. */
  label: string;
  onPress: () => void;
  testID?: string;
}) {
  const { colors } = useTheme();
  return (
    <Pressable
      testID={testID}
      onPress={onPress}
      accessibilityRole="button"
      accessibilityLabel={label}
      style={({ pressed }) => ({
        width: TOUCH,
        height: TOUCH,
        borderRadius: radius.md,
        borderWidth: 1.5,
        borderColor: colors.primary,
        alignItems: 'center',
        justifyContent: 'center',
        opacity: pressed ? 0.7 : 1,
      })}
    >
      <Icon name={icon} size={22} color={colors.primary} />
    </Pressable>
  );
}
