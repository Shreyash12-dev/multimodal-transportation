// Rows and the page frame every screen sits in.
import type { ReactNode } from 'react';
import { KeyboardAvoidingView, Platform, ScrollView, View, type StyleProp, type ViewStyle } from 'react-native';
import Animated, { FadeIn } from 'react-native-reanimated';
import { SafeAreaView, type Edge } from 'react-native-safe-area-context';

import { border, motion, size, spacing, useTheme } from '@/theme';

export function Row({
  children,
  style,
  wrap = true,
  testID,
}: {
  children: ReactNode;
  style?: StyleProp<ViewStyle>;
  wrap?: boolean;
  testID?: string;
}) {
  return (
    <View
      testID={testID}
      style={[
        { flexDirection: 'row', flexWrap: wrap ? 'wrap' : 'nowrap', alignItems: 'center', gap: spacing.sm },
        style,
      ]}
    >
      {children}
    </View>
  );
}

const column = { width: '100%' as const, maxWidth: size.contentMax, alignSelf: 'center' as const };

export interface ScreenProps {
  children: ReactNode;
  /** Fixed above the scrolling content, full width (a Header or a hero). */
  header?: ReactNode;
  /** Scrolls with the content, full width, above the padded column (the Plan hero). */
  hero?: ReactNode;
  /** Fixed below the content: the main action. */
  footer?: ReactNode;
  /** Screens without a header add 'top'. */
  edges?: Edge[];
  /** false when the content is a list that scrolls itself (CardList). */
  scroll?: boolean;
  testID?: string;
}

export function Screen({
  children,
  header,
  hero,
  footer,
  edges = ['left', 'right'],
  scroll = true,
  testID,
}: ScreenProps) {
  const { colors } = useTheme();
  return (
    <SafeAreaView testID={testID} edges={edges} style={{ flex: 1, backgroundColor: colors.background }}>
      <KeyboardAvoidingView behavior={Platform.OS === 'ios' ? 'padding' : undefined} style={{ flex: 1 }}>
        {header}
        {scroll ? (
          <ScrollView keyboardShouldPersistTaps="handled" contentContainerStyle={{ flexGrow: 1 }}>
            {hero}
            {/* Reanimated skips this fade when the phone asks for reduced motion. */}
            <Animated.View
              entering={FadeIn.duration(motion.base)}
              style={[column, { flexGrow: 1, padding: spacing.lg, gap: spacing.lg }]}
            >
              {children}
            </Animated.View>
          </ScrollView>
        ) : (
          <View style={[column, { flex: 1 }]}>{children}</View>
        )}
        {footer ? (
          <View style={{ borderTopWidth: border.thin, borderColor: colors.border, backgroundColor: colors.surface }}>
            <View style={[column, { paddingHorizontal: spacing.lg, paddingVertical: spacing.md, gap: spacing.sm }]}>
              {footer}
            </View>
          </View>
        ) : null}
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}
