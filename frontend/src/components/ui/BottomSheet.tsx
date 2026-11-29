// A panel that slides up from the bottom. No slide when the phone asks for reduced motion. BottomSheet opens
// over a screen; SheetScreen is a screen of its own drawn as a sheet, so it keeps its route.
import type { ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { KeyboardAvoidingView, Modal, Platform, Pressable, ScrollView, View } from 'react-native';
import Animated, { FadeIn, SlideInDown } from 'react-native-reanimated';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { border, motion, radius, size, spacing, useTheme } from '@/theme';

import { IconButton } from './Button';
import { AppText } from './Text';

interface SheetProps {
  title: string;
  onClose: () => void;
  children: ReactNode;
  /** Fixed below the scrolling content: the actions. */
  footer?: ReactNode;
  testID?: string;
}

function SheetPanel({ title, onClose, children, footer, testID }: SheetProps) {
  const theme = useTheme();
  const { colors } = theme;
  const { t } = useTranslation();
  const insets = useSafeAreaInsets();
  return (
    <KeyboardAvoidingView
      testID={testID}
      behavior={Platform.OS === 'ios' ? 'padding' : 'height'}
      style={{ flex: 1 }}
    >
      <Animated.View
        entering={FadeIn.duration(motion.base)}
        style={{ flex: 1, justifyContent: 'flex-end', backgroundColor: colors.scrim }}
      >
        <Pressable
          style={{ flex: 1 }}
          onPress={onClose}
          accessibilityRole="button"
          accessibilityLabel={t('common.close')}
        />
        <Animated.View
          entering={SlideInDown.duration(motion.slow)}
          accessibilityViewIsModal
          style={[
            {
              maxHeight: '88%',
              width: '100%',
              maxWidth: size.contentMax,
              alignSelf: 'center',
              backgroundColor: colors.background,
              borderTopLeftRadius: radius.sheet,
              borderTopRightRadius: radius.sheet,
              borderWidth: border.thin,
              borderColor: colors.border,
              paddingBottom: insets.bottom,
            },
            theme.raised,
          ]}
        >
          <View
            style={{
              alignSelf: 'center',
              width: size.iconXl,
              height: size.waveBar,
              borderRadius: radius.bar,
              backgroundColor: colors.controlBorder,
              marginTop: spacing.sm,
            }}
          />
          <View style={{ flexDirection: 'row', alignItems: 'center', gap: spacing.sm, paddingLeft: spacing.lg, paddingRight: spacing.sm }}>
            <AppText variant="heading" style={{ flex: 1 }}>
              {title}
            </AppText>
            <IconButton icon="close" label={t('common.close')} onPress={onClose} variant="plain" testID="sheet-close" />
          </View>
          <ScrollView
            keyboardShouldPersistTaps="handled"
            contentContainerStyle={{ padding: spacing.lg, gap: spacing.lg }}
          >
            {children}
          </ScrollView>
          {footer ? (
            <View
              style={{
                borderTopWidth: border.thin,
                borderColor: colors.border,
                paddingHorizontal: spacing.lg,
                paddingVertical: spacing.md,
                gap: spacing.sm,
              }}
            >
              {footer}
            </View>
          ) : null}
        </Animated.View>
      </Animated.View>
    </KeyboardAvoidingView>
  );
}

export function BottomSheet({ visible, ...sheet }: SheetProps & { visible: boolean }) {
  return (
    <Modal visible={visible} transparent animationType="none" onRequestClose={sheet.onClose}>
      <SheetPanel {...sheet} />
    </Modal>
  );
}

/** The whole content of a route shown with a transparent presentation: the screen behind stays visible. */
export function SheetScreen(sheet: SheetProps) {
  return <SheetPanel {...sheet} />;
}
