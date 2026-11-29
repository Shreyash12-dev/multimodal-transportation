// S02: three large buttons. The choice is stored on the phone and sent as language_hint with every plan.
import { router } from 'expo-router';
import { useTranslation } from 'react-i18next';
import { View } from 'react-native';

import { AppText, Button, Screen } from '@/components/ui';
import { LANGUAGE_NAMES } from '@/i18n/content';
import { usePrefs } from '@/store/prefs';
import { spacing } from '@/theme';
import type { Language } from '@/types';

export default function ChooseLanguage() {
  const { t } = useTranslation();
  const current = usePrefs((s) => s.language);

  const choose = (language: Language) => {
    usePrefs.getState().setLanguage(language);
    router.replace('/login');
  };

  return (
    <Screen testID="language" edges={['top', 'bottom', 'left', 'right']}>
      <View style={{ flex: 1, justifyContent: 'center', gap: spacing.md }}>
        <AppText variant="title" center>
          {t('language.title')}
        </AppText>
        {(Object.keys(LANGUAGE_NAMES) as Language[]).map((language) => (
          <Button
            key={language}
            testID={`language-${language}`}
            label={LANGUAGE_NAMES[language]}
            variant={language === current ? 'primary' : 'secondary'}
            onPress={() => choose(language)}
            style={{ minHeight: 72 }}
          />
        ))}
        <AppText variant="small" muted center>
          {t('language.subtitle')}
        </AppText>
      </View>
    </Screen>
  );
}
