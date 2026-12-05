// About (S16): what is an estimate, that tickets are demo, the consent given, and the data credits.
import Constants from 'expo-constants';
import { useTranslation } from 'react-i18next';
import { View } from 'react-native';

import { GRIEVANCE_CONTACT } from '@/api/config';
import { usePrefs } from '@/store/prefs';
import { spacing, useTheme } from '@/theme';
import { formatDate, localDigits } from '@/utils/format';

import { AppText, Card, Icon, Row, type IconName } from './ui';

/** The points of the consent text accepted on first start (onboarding.consent.*). */
export const CONSENT_ITEMS: { key: string; icon: IconName }[] = [
  { key: 'phone', icon: 'phone-outline' },
  { key: 'location', icon: 'map-marker-outline' },
  { key: 'voice', icon: 'microphone-outline' },
  { key: 'preferences', icon: 'tune-variant' },
  { key: 'feedback', icon: 'account-group-outline' },
  { key: 'sharing', icon: 'share-variant-outline' },
  { key: 'keep', icon: 'calendar-clock-outline' },
];

export function ConsentList() {
  const { t } = useTranslation();
  const { colors } = useTheme();
  return (
    <View style={{ gap: spacing.md }}>
      {CONSENT_ITEMS.map((item) => (
        <Row key={item.key} wrap={false} style={{ alignItems: 'flex-start', gap: spacing.md }}>
          <Icon name={item.icon} color={colors.primary} />
          <AppText variant="small" style={{ flex: 1 }}>
            {t(`onboarding.consent.${item.key}`)}
          </AppText>
        </Row>
      ))}
    </View>
  );
}

function Part({ title, text }: { title: string; text: string }) {
  return (
    <View style={{ gap: spacing.xs }}>
      <AppText weight="semibold">{title}</AppText>
      <AppText variant="small">{text}</AppText>
    </View>
  );
}

export function AboutCard() {
  const { t } = useTranslation();
  const lang = usePrefs((s) => s.language);
  const consentAt = usePrefs((s) => s.consentAt);
  const version = Constants.expoConfig?.version;
  return (
    <Card testID="about">
      <AppText variant="heading">{t('profile.about')}</AppText>
      <Part title={t('profile.estimatesTitle')} text={t('profile.estimates')} />
      <Part title={t('profile.ticketsTitle')} text={t('profile.tickets')} />
      <AppText weight="semibold">{t('profile.privacyTitle')}</AppText>
      <AppText variant="small">{t('onboarding.consent.intro')}</AppText>
      <ConsentList />
      <AppText variant="small">{t('onboarding.consent.rights', { contact: GRIEVANCE_CONTACT })}</AppText>
      {consentAt ? (
        <AppText variant="small" muted testID="consent-date">
          {t('profile.consentOn', { date: formatDate(consentAt, lang) })}
        </AppText>
      ) : null}
      <View style={{ gap: spacing.xs }}>
        <AppText weight="semibold">{t('profile.credits')}</AppText>
        <AppText variant="small">{t('profile.creditWeather')}</AppText>
        <AppText variant="small">{t('profile.creditMap')}</AppText>
      </View>
      {version ? (
        <AppText variant="caption" muted>
          {t('profile.version', { version: localDigits(version, lang) })}
        </AppText>
      ) : null}
    </Card>
  );
}
