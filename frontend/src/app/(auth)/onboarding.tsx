// S01: three cards (Next / Skip), then the data consent, which must be accepted (DPDP).
import { router } from 'expo-router';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { View } from 'react-native';

import { AppText, Button, Card, Icon, Row, Screen, type IconName } from '@/components/ui';
import { useConfig } from '@/hooks/useConfig';
import { usePrefs } from '@/store/prefs';
import { spacing, useTheme } from '@/theme';
import { localDigits } from '@/utils/format';
import { toIstIso } from '@/utils/time';

const CARDS: { key: 'card1' | 'card2' | 'card3'; icon: IconName }[] = [
  { key: 'card1', icon: 'git-compare' },
  { key: 'card2', icon: 'alarm' },
  { key: 'card3', icon: 'mic' },
];
const CONSENT_ITEMS: { key: string; icon: IconName }[] = [
  { key: 'phone', icon: 'call' },
  { key: 'location', icon: 'location' },
  { key: 'voice', icon: 'mic' },
  { key: 'preferences', icon: 'options' },
  { key: 'feedback', icon: 'people' },
];

export default function Onboarding() {
  const { t } = useTranslation();
  const { colors } = useTheme();
  const lang = usePrefs((s) => s.language);
  const [step, setStep] = useState(0);
  const config = useConfig();
  const card = CARDS[step];
  const total = CARDS.length + 1;

  const agree = () => {
    usePrefs.getState().acceptConsent(toIstIso(new Date()));
    router.replace(usePrefs.getState().languageChosen ? '/login' : '/language');
  };

  return (
    <Screen
      testID="onboarding"
      edges={['top', 'bottom', 'left', 'right']}
      footer={
        card ? (
          <>
            <Button label={t('common.next')} onPress={() => setStep(step + 1)} testID="onboarding-next" />
            <Button
              label={t('common.skip')}
              variant="text"
              onPress={() => setStep(CARDS.length)}
              testID="onboarding-skip"
            />
          </>
        ) : (
          <>
            <Button label={t('onboarding.consent.agree')} onPress={agree} testID="consent-agree" />
            <AppText variant="small" muted center>
              {t('onboarding.consent.required')}
            </AppText>
          </>
        )
      }
    >
      <AppText variant="small" muted center>
        {t('onboarding.step', {
          current: localDigits(String(step + 1), lang),
          total: localDigits(String(total), lang),
        })}
      </AppText>
      {card ? (
        <View style={{ flex: 1, justifyContent: 'center', alignItems: 'center', gap: spacing.lg }}>
          <Icon name={card.icon} size={96} color={colors.primary} />
          <AppText variant="title" center>
            {t(`onboarding.${card.key}.title`)}
          </AppText>
          <AppText muted center>
            {t(`onboarding.${card.key}.body`)}
          </AppText>
        </View>
      ) : (
        <>
          <AppText variant="title">{t('onboarding.consent.title')}</AppText>
          <AppText>{t('onboarding.consent.intro')}</AppText>
          <Card>
            {CONSENT_ITEMS.map((item) => (
              <Row key={item.key} style={{ flexWrap: 'nowrap', alignItems: 'flex-start' }}>
                <Icon name={item.icon} color={colors.primary} />
                <AppText variant="small" style={{ flex: 1 }}>
                  {t(`onboarding.consent.${item.key}`)}
                </AppText>
              </Row>
            ))}
          </Card>
          <AppText variant="small">{t('onboarding.consent.rights')}</AppText>
        </>
      )}
      {config.isError ? (
        <AppText variant="small" muted center testID="onboarding-offline">
          {t('onboarding.offlineConfig')}
        </AppText>
      ) : null}
    </Screen>
  );
}
