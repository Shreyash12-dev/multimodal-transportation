// Badge: a status with meaning (crowd, estimate), always icon and text. Tag: a neutral label.
// ModeBadge: how a leg travels, in the colour of that mode or metro line.
import { View } from 'react-native';

import { border, metroLines, radius, size, spacing, useTheme, type BadgeTone, type Pair } from '@/theme';

import { Icon, MODE_ICONS, type IconName, type Mode } from './Icon';
import { AppText } from './Text';

function Label({ icon, text, pair, edge, accessibilityLabel, testID }: {
  icon: IconName;
  text: string;
  pair: Pair;
  edge?: string;
  accessibilityLabel?: string;
  testID?: string;
}) {
  return (
    <View
      testID={testID}
      accessible
      accessibilityLabel={accessibilityLabel ?? text}
      style={{
        alignSelf: 'flex-start',
        maxWidth: '100%',
        flexDirection: 'row',
        alignItems: 'center',
        gap: spacing.xs,
        backgroundColor: pair.bg,
        borderRadius: radius.control,
        borderWidth: border.thin,
        borderColor: edge ?? pair.bg,
        paddingHorizontal: spacing.sm,
        paddingVertical: spacing.xxs,
      }}
    >
      <Icon name={icon} size={size.iconSm} color={pair.fg} />
      <View style={{ flexShrink: 1 }}>
        <AppText variant="caption" weight="semibold" color={pair.fg} numeric>
          {text}
        </AppText>
      </View>
    </View>
  );
}

export function Badge({ tone, icon, label, accessibilityLabel }: {
  tone: BadgeTone;
  icon: IconName;
  label: string;
  accessibilityLabel?: string;
}) {
  const { badges } = useTheme();
  return <Label icon={icon} text={label} pair={badges[tone]} accessibilityLabel={accessibilityLabel} />;
}

export function Tag({
  label,
  icon = 'information-outline',
  testID,
}: {
  label: string;
  icon?: IconName;
  testID?: string;
}) {
  const { colors } = useTheme();
  return (
    <Label
      testID={testID}
      icon={icon}
      text={label}
      pair={{ bg: colors.surface, fg: colors.textMuted }}
      edge={colors.controlBorder}
    />
  );
}

/** Pune Metro line of a route id ("PUN:PL" Purple, "PUN:AL" Aqua), else null. */
export function metroLine(routeId?: string | null): keyof typeof metroLines | null {
  if (routeId === 'PUN:PL') return 'purple';
  if (routeId === 'PUN:AL') return 'aqua';
  return null;
}

export function useModeColors(mode: Mode, routeId?: string | null): Pair {
  const { colors, badges } = useTheme();
  const line = mode === 'metro' ? metroLine(routeId) : null;
  if (line) return metroLines[line];
  switch (mode) {
    case 'bus':
    case 'metro':
      return { bg: colors.primary, fg: colors.onPrimary };
    case 'train':
      return { bg: colors.secondary, fg: colors.onSecondary };
    case 'auto':
      return { bg: colors.accent, fg: colors.onAccent };
    default:
      return badges.estimate;
  }
}

export function ModeBadge({ mode, label, routeId, accessibilityLabel }: {
  mode: Mode;
  label: string;
  routeId?: string | null;
  /** What a screen reader says when the label alone does not name the mode. */
  accessibilityLabel?: string;
}) {
  const pair = useModeColors(mode, routeId);
  return (
    <Label
      testID={`mode-${mode}`}
      icon={MODE_ICONS[mode]}
      text={label}
      pair={pair}
      accessibilityLabel={accessibilityLabel}
    />
  );
}
