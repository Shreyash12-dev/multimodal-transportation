import { View } from 'react-native';

import { spacing, useTheme } from '@/theme';

import { AppText, Button, Card, Icon, type ButtonProps, type IconName } from './ui';

export interface StateAction {
  label: string;
  onPress: () => void;
  variant?: ButtonProps['variant'];
  disabled?: boolean;
  testID?: string;
}

export function EmptyOrErrorState({
  title,
  message,
  icon = 'alert-circle',
  actions = [],
  testID = 'state',
}: {
  title: string;
  message?: string;
  icon?: IconName;
  actions?: StateAction[];
  testID?: string;
}) {
  const { colors } = useTheme();
  return (
    <Card testID={testID} style={{ alignItems: 'stretch' }}>
      <View style={{ alignItems: 'center', gap: spacing.sm }} accessibilityLiveRegion="polite">
        <Icon name={icon} size={32} color={colors.textMuted} />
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
