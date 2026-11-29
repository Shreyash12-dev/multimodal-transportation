// S02: three large buttons. The choice is stored on the phone and sent as language_hint with every plan.
import { router } from 'expo-router';
import { useTranslation } from 'react-i18next';
import { View } from 'react-native';
import Animated, { FadeInDown } from 'react-native-reanimated';

import { AppText, Card, Icon, Illustration, Screen } from '@/components/ui';
import { LANGUAGE_HINTS, LANGUAGE_NAMES } from '@/i18n/content';
import { usePrefs } from '@/store/prefs';
import { motion, size, spacing, useTheme } from '@/theme';
import type { Language } from '@/types';

export default function ChooseLanguage() {
  const { t } = useTranslation();
  const { colors } = useTheme();
  const current = usePrefs((s) => s.language);

  const choose = (language: Language) => {
    usePrefs.getState().setLanguage(language);
    router.replace('/login');
  };

  return (
    <Screen testID="language" edges={['top', 'bottom', 'left', 'right']}>
      <View style={{ flex: 1, justifyContent: 'center', gap: spacing.lg }}>
        <View style={{ alignItems: 'center', gap: spacing.sm }}>
          <Illustration name="voice" width={size.illustrationSm} />
          <AppText variant="title" center>
            {t('language.title')}
          </AppText>
        </View>
        {(Object.keys(LANGUAGE_NAMES) as Language[]).map((language, index) => (
          <Animated.View key={language} entering={FadeInDown.duration(motion.base).delay(index * motion.fast)}>
            <Card
              testID={`language-${language}`}
              selected={language === current}
              onPress={() => choose(language)}
              accessibilityLabel={`${LANGUAGE_NAMES[language]}. ${LANGUAGE_HINTS[language]}`}
              style={{ minHeight: size.choice, flexDirection: 'row', alignItems: 'center' }}
            >
              <View style={{ flex: 1 }}>
                <AppText variant="title">{LANGUAGE_NAMES[language]}</AppText>
                <AppText variant="small" muted>
                  {LANGUAGE_HINTS[language]}
                </AppText>
              </View>
              <Icon
                name={language === current ? 'check-circle' : 'chevron-right'}
                size={size.iconLg}
                color={language === current ? colors.primary : colors.textMuted}
              />
            </Card>
          </Animated.View>
        ))}
        <AppText variant="small" muted center>
          {t('language.subtitle')}
        </AppText>
      </View>
    </Screen>
  );
}
