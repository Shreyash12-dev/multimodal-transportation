// A row with an icon, a title, optional detail and something at the end. Pressable when onPress is given.
// Also the small controls that live in rows: SwitchRow and Stepper.
import type { ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { Switch, View } from 'react-native';

import { radius, size, spacing, useTheme } from '@/theme';

import { IconButton } from './Button';
import { Icon, type IconName } from './Icon';
import { PressableScale } from './PressableScale';
import { AppText } from './Text';

export interface ListItemProps {
  title: string;
  subtitle?: string;
  /** Small text above the title ("From", "To"). */
  overline?: string;
  icon?: IconName;
  iconColor?: string;
  trailing?: ReactNode;
  onPress?: () => void;
  testID?: string;
}

export function ListItem({ title, subtitle, overline, icon, iconColor, trailing, onPress, testID }: ListItemProps) {
  const { colors } = useTheme();
  const content = (
    <>
      {icon ? (
        <View
          style={{
            width: size.iconXl,
            height: size.iconXl,
            borderRadius: radius.control,
            backgroundColor: colors.sunken,
            alignItems: 'center',
            justifyContent: 'center',
          }}
        >
          <Icon name={icon} color={iconColor ?? colors.primary} />
        </View>
      ) : null}
      <View style={{ flex: 1, minWidth: 0 }}>
        {overline ? (
          <AppText variant="caption" muted>
            {overline}
          </AppText>
        ) : null}
        <AppText weight="medium">{title}</AppText>
        {subtitle ? (
          <AppText variant="small" muted>
            {subtitle}
          </AppText>
        ) : null}
      </View>
      {trailing ?? (onPress ? <Icon name="chevron-right" color={colors.textMuted} /> : null)}
    </>
  );
  const style = {
    minHeight: size.touch,
    flexDirection: 'row' as const,
    alignItems: 'center' as const,
    gap: spacing.md,
    paddingVertical: spacing.xs,
  };
  return onPress ? (
    <PressableScale
      testID={testID}
      onPress={onPress}
      accessibilityRole="button"
      accessibilityLabel={[overline, title, subtitle].filter(Boolean).join(', ')}
      style={style}
    >
      {content}
    </PressableScale>
  ) : (
    <View testID={testID} style={style}>
      {content}
    </View>
  );
}

export function SwitchRow({
  label,
  value,
  onChange,
  icon,
  disabled,
  testID,
}: {
  label: string;
  value: boolean;
  onChange: (value: boolean) => void;
  icon?: IconName;
  disabled?: boolean;
  testID?: string;
}) {
  const { colors } = useTheme();
  return (
    <ListItem
      title={label}
      icon={icon}
      trailing={
        <Switch
          testID={testID}
          accessibilityLabel={label}
          value={value}
          onValueChange={onChange}
          disabled={disabled}
          trackColor={{ true: colors.primary, false: colors.controlBorder }}
          thumbColor={colors.surface}
          // react-native-web colours the thumb of an "on" switch from this prop.
          {...{ activeThumbColor: colors.surface }}
        />
      }
    />
  );
}

export function Stepper({
  label,
  valueText,
  onMinus,
  onPlus,
  disabled,
}: {
  label: string;
  valueText: string;
  onMinus: () => void;
  onPlus: () => void;
  disabled?: boolean;
}) {
  const { t } = useTranslation();
  return (
    <View style={{ flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: spacing.sm }}>
      <AppText weight="medium" style={{ flexGrow: 1, flexShrink: 1 }}>
        {label}
      </AppText>
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: spacing.sm }}>
        <IconButton
          icon="minus"
          label={t('common.decrease', { label })}
          onPress={onMinus}
          disabled={disabled}
          testID="stepper-minus"
        />
        <AppText
          weight="semibold"
          numeric
          center
          accessibilityLabel={`${label}: ${valueText}`}
          accessibilityLiveRegion="polite"
          style={{ minWidth: size.stepperValue }}
        >
          {valueText}
        </AppText>
        <IconButton
          icon="plus"
          label={t('common.increase', { label })}
          onPress={onPlus}
          disabled={disabled}
          testID="stepper-plus"
        />
      </View>
    </View>
  );
}
