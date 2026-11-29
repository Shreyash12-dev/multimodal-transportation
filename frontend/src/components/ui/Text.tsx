import type { ReactNode } from 'react';
import { Text, type TextProps } from 'react-native';

import { fontFamily, fontScale, tabularNums, type, useTheme, type TextVariant, type Weight } from '@/theme';

export interface AppTextProps extends TextProps {
  variant?: TextVariant;
  weight?: Weight;
  muted?: boolean;
  color?: string;
  center?: boolean;
  /** Times, prices and other figures that should line up. */
  numeric?: boolean;
  children?: ReactNode;
}

const HEADINGS: TextVariant[] = ['display', 'title', 'heading'];

export function AppText({
  variant = 'body',
  weight,
  muted,
  color,
  center,
  numeric,
  style,
  children,
  ...rest
}: AppTextProps) {
  const { colors } = useTheme();
  const heading = HEADINGS.includes(variant);
  const large = variant === 'display' || variant === 'title';
  return (
    <Text
      accessibilityRole={heading ? 'header' : undefined}
      maxFontSizeMultiplier={large ? fontScale.display : fontScale.text}
      {...rest}
      style={[
        type[variant],
        {
          fontFamily: fontFamily[weight ?? (heading ? 'semibold' : 'regular')],
          color: color ?? (muted ? colors.textMuted : colors.text),
          textAlign: center ? 'center' : undefined,
        },
        numeric ? tabularNums : null,
        style,
      ]}
    >
      {children}
    </Text>
  );
}
