// Nothing to show, or something went wrong: a drawing or icon, what happened, and what to do.
import { View } from 'react-native';

import { radius, size, spacing, useTheme } from '@/theme';

import { Button, type ButtonVariant } from './Button';
import { Card } from './Card';
import { Icon, type IconName } from './Icon';
import { Illustration, type IllustrationName } from './Illustration';
import { AppText } from './Text';

export interface StateAction {
  label: string;
  onPress: () => void;
  variant?: ButtonVariant;
  disabled?: boolean;
  testID?: string;
}

export function EmptyState({
  title,
  message,
  illustration,
  icon = 'alert-circle-outline',
  actions = [],
  testID = 'state',
}: {
  title: string;
  message?: string;
  illustration?: IllustrationName;
  /** Shown when there is no drawing (errors and notices inside a screen). */
  icon?: IconName;
  actions?: StateAction[];
  testID?: string;
}) {
  const { colors } = useTheme();
  return (
    <Card testID={testID}>
      <View style={{ alignItems: 'center', gap: spacing.sm }} accessibilityLiveRegion="polite">
        {illustration ? (
          <Illustration name={illustration} width={size.illustrationSm} />
        ) : (
          <View
            style={{
              width: size.touch,
              height: size.touch,
              borderRadius: radius.control,
              backgroundColor: colors.sunken,
              alignItems: 'center',
              justifyContent: 'center',
            }}
          >
            <Icon name={icon} size={size.iconLg} color={colors.textMuted} />
          </View>
        )}
        <AppText variant="heading" center>
          {title}
        </AppText>
        {message ? (
          <AppText muted center>
            {message}
          </AppText>
        ) : null}
      </View>
      {actions.map((action) => (
        <Button key={action.label} {...action} />
      ))}
    </Card>
  );
}
