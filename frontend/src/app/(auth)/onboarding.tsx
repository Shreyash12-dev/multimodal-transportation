// S01: three illustrated cards (Next / Skip), then the data consent, which must be accepted (DPDP).
import { router } from 'expo-router';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { View } from 'react-native';
import Animated, { FadeInRight } from 'react-native-reanimated';

import {
  AppText,
  Button,
  Card,
  Icon,
  Illustration,
  PageDots,
  Row,
  Screen,
  type IconName,
  type IllustrationName,
} from '@/components/ui';
import { useConfig } from '@/hooks/useConfig';
import { usePrefs } from '@/store/prefs';
import { motion, size, spacing, useTheme } from '@/theme';
import { localDigits } from '@/utils/format';
import { toIstIso } from '@/utils/time';

const CARDS: { key: 'card1' | 'card2' | 'card3'; art: IllustrationName }[] = [
  { key: 'card1', art: 'compare' },
  { key: 'card2', art: 'timing' },
  { key: 'card3', art: 'voice' },
];
const CONSENT_ITEMS: { key: string; icon: IconName }[] = [
  { key: 'phone', icon: 'phone-outline' },
  { key: 'location', icon: 'map-marker-outline' },
  { key: 'voice', icon: 'microphone-outline' },
  { key: 'preferences', icon: 'tune-variant' },
  { key: 'feedback', icon: 'account-group-outline' },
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

  const dots = (
    <PageDots
      count={total}
      index={step}
      label={t('onboarding.step', {
        current: localDigits(String(step + 1), lang),
        total: localDigits(String(total), lang),
      })}
    />
  );

  return (
    <Screen
      testID="onboarding"
      edges={['top', 'bottom', 'left', 'right']}
      footer={
        <>
          {dots}
          {card ? (
            <>
              <Button label={t('common.next')} variant="cta" onPress={() => setStep(step + 1)} testID="onboarding-next" />
              <Button
                label={t('common.skip')}
                variant="ghost"
                onPress={() => setStep(CARDS.length)}
                testID="onboarding-skip"
              />
            </>
          ) : (
            <>
              <Button label={t('onboarding.consent.agree')} variant="cta" onPress={agree} testID="consent-agree" />
              <AppText variant="caption" muted center>
                {t('onboarding.consent.required')}
              </AppText>
            </>
          )}
        </>
      }
    >
      {card ? (
        <Animated.View
          key={card.key}
          entering={FadeInRight.duration(motion.slow)}
          style={{ flex: 1, justifyContent: 'center', alignItems: 'center', gap: spacing.xl }}
        >
          <Card style={{ alignSelf: 'stretch', alignItems: 'center', paddingVertical: spacing.xl }}>
            <Illustration name={card.art} width={size.illustration} />
          </Card>
          <View style={{ gap: spacing.sm }}>
            <AppText variant="title" center>
              {t(`onboarding.${card.key}.title`)}
            </AppText>
            <AppText muted center>
              {t(`onboarding.${card.key}.body`)}
            </AppText>
          </View>
        </Animated.View>
      ) : (
        <Animated.View entering={FadeInRight.duration(motion.slow)} style={{ gap: spacing.lg }}>
          <AppText variant="title">{t('onboarding.consent.title')}</AppText>
          <AppText>{t('onboarding.consent.intro')}</AppText>
          <Card>
            {CONSENT_ITEMS.map((item) => (
              <Row key={item.key} wrap={false} style={{ alignItems: 'flex-start', gap: spacing.md }}>
                <Icon name={item.icon} color={colors.primary} />
                <AppText variant="small" style={{ flex: 1 }}>
                  {t(`onboarding.consent.${item.key}`)}
                </AppText>
              </Row>
            ))}
          </Card>
          <AppText variant="small">{t('onboarding.consent.rights')}</AppText>
        </Animated.View>
      )}
      {config.isError ? (
        <AppText variant="small" muted center testID="onboarding-offline">
          {t('onboarding.offlineConfig')}
        </AppText>
      ) : null}
    </Screen>
  );
}
