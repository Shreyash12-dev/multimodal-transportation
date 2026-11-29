// Text entry: Input (labelled field), SearchBar and OtpInput (six boxes over one real field).
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { TextInput, View, type TextInputProps } from 'react-native';

import { border, fontFamily, fontScale, radius, size, spacing, type, useTheme } from '@/theme';

import { IconButton } from './Button';
import { Icon, type IconName } from './Icon';
import { AppText } from './Text';

/** The box already shows the focus; the browser's own ring would double it. */
const noRing = { outlineStyle: 'solid', outlineWidth: 0 } as const;

export interface InputProps extends TextInputProps {
  label: string;
  error?: string | null;
  icon?: IconName;
}

export function Input({ label, error, icon, style, onFocus, onBlur, multiline, ...input }: InputProps) {
  const { colors } = useTheme();
  const [focused, setFocused] = useState(false);
  return (
    <View style={{ gap: spacing.xs }}>
      <AppText variant="small" weight="medium">
        {label}
      </AppText>
      <View
        style={{
          minHeight: size.button,
          flexDirection: 'row',
          alignItems: multiline ? 'flex-start' : 'center',
          gap: spacing.sm,
          borderWidth: focused ? border.focus : border.thin,
          borderColor: error ? colors.danger : focused ? colors.primary : colors.controlBorder,
          borderRadius: radius.control,
          paddingHorizontal: spacing.md,
          backgroundColor: colors.surface,
        }}
      >
        {icon ? <Icon name={icon} color={colors.textMuted} /> : null}
        <TextInput
          accessibilityLabel={label}
          placeholderTextColor={colors.textMuted}
          maxFontSizeMultiplier={fontScale.text}
          multiline={multiline}
          onFocus={(event) => {
            setFocused(true);
            onFocus?.(event);
          }}
          onBlur={(event) => {
            setFocused(false);
            onBlur?.(event);
          }}
          {...input}
          style={[
            type.body,
            {
              flex: 1,
              minWidth: 0,
              minHeight: size.touch,
              paddingVertical: spacing.sm,
              color: colors.text,
              fontFamily: fontFamily.regular,
              ...noRing,
              textAlignVertical: multiline ? 'top' : 'center',
            },
            style,
          ]}
        />
      </View>
      {error ? (
        <View style={{ flexDirection: 'row', alignItems: 'flex-start', gap: spacing.xs }}>
          <Icon name="alert-circle-outline" size={size.iconSm} color={colors.danger} />
          <AppText variant="small" color={colors.danger} accessibilityLiveRegion="polite" style={{ flex: 1 }}>
            {error}
          </AppText>
        </View>
      ) : null}
    </View>
  );
}

export function SearchBar({
  label,
  value,
  onChangeText,
  testID,
  autoFocus,
}: {
  label: string;
  value: string;
  onChangeText: (text: string) => void;
  testID?: string;
  autoFocus?: boolean;
}) {
  const { colors } = useTheme();
  const { t } = useTranslation();
  const [focused, setFocused] = useState(false);
  return (
    <View
      style={{
        minHeight: size.button,
        flexDirection: 'row',
        alignItems: 'center',
        gap: spacing.sm,
        borderWidth: focused ? border.focus : border.thin,
        borderColor: focused ? colors.primary : colors.controlBorder,
        borderRadius: radius.control,
        paddingLeft: spacing.md,
        backgroundColor: colors.surface,
      }}
    >
      <Icon name="magnify" color={colors.textMuted} />
      <TextInput
        testID={testID}
        accessibilityLabel={label}
        accessibilityRole="search"
        placeholder={label}
        placeholderTextColor={colors.textMuted}
        maxFontSizeMultiplier={fontScale.compact}
        value={value}
        onChangeText={onChangeText}
        autoFocus={autoFocus}
        autoCorrect={false}
        returnKeyType="search"
        onFocus={() => setFocused(true)}
        onBlur={() => setFocused(false)}
        style={[
          type.body,
          { flex: 1, minWidth: 0, minHeight: size.touch, color: colors.text, fontFamily: fontFamily.regular, ...noRing },
        ]}
      />
      {value ? <IconButton icon="close" label={t('common.clear')} onPress={() => onChangeText('')} variant="plain" /> : null}
    </View>
  );
}

export function OtpInput({
  label,
  value,
  onChangeText,
  onSubmitEditing,
  error,
  length = 6,
  testID,
}: {
  label: string;
  value: string;
  onChangeText: (text: string) => void;
  onSubmitEditing?: () => void;
  error?: string | null;
  length?: number;
  testID?: string;
}) {
  const { colors } = useTheme();
  const [focused, setFocused] = useState(false);
  return (
    <View style={{ gap: spacing.sm }}>
      <AppText variant="small" weight="medium">
        {label}
      </AppText>
      <View>
        <View
          style={{ flexDirection: 'row', gap: spacing.sm }}
          accessibilityElementsHidden
          importantForAccessibility="no-hide-descendants"
        >
          {Array.from({ length }, (_, index) => {
            const active = focused && index === Math.min(value.length, length - 1);
            return (
              <View
                key={index}
                style={{
                  flex: 1,
                  minHeight: size.otpBox,
                  alignItems: 'center',
                  justifyContent: 'center',
                  borderRadius: radius.control,
                  borderWidth: active ? border.focus : border.thin,
                  borderColor: error ? colors.danger : active ? colors.primary : colors.controlBorder,
                  backgroundColor: colors.surface,
                }}
              >
                <AppText variant="title" numeric maxFontSizeMultiplier={fontScale.compact}>
                  {value[index] ?? ''}
                </AppText>
              </View>
            );
          })}
        </View>
        {/* One real field over the boxes: paste, autofill and screen readers work as usual. */}
        <TextInput
          testID={testID}
          accessibilityLabel={label}
          value={value}
          onChangeText={onChangeText}
          onSubmitEditing={onSubmitEditing}
          onFocus={() => setFocused(true)}
          onBlur={() => setFocused(false)}
          keyboardType="number-pad"
          autoComplete="one-time-code"
          textContentType="oneTimeCode"
          maxLength={length}
          autoFocus
          caretHidden
          style={{
            position: 'absolute',
            top: 0,
            left: 0,
            right: 0,
            bottom: 0,
            opacity: 0.02,
            color: 'transparent',
            ...noRing,
          }}
        />
      </View>
      {error ? (
        <View style={{ flexDirection: 'row', alignItems: 'flex-start', gap: spacing.xs }}>
          <Icon name="alert-circle-outline" size={size.iconSm} color={colors.danger} />
          <AppText variant="small" color={colors.danger} accessibilityLiveRegion="polite" style={{ flex: 1 }}>
            {error}
          </AppText>
        </View>
      ) : null}
    </View>
  );
}
