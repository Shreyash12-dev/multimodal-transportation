// "Understanding, Finding routes, Scoring, Ranking" while /v1/plan runs. The call reports no progress, so
// the stages advance by time and stay on the last one until the answer arrives.
import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { ActivityIndicator, View } from 'react-native';

import { spacing, useTheme } from '@/theme';

import { AppText, Card, Icon, Row } from './ui';

export const STAGES = ['understanding', 'routes', 'scoring', 'ranking'] as const;
const STAGE_MS = 450;

export function LoadingStages() {
  const { t } = useTranslation();
  const { colors } = useTheme();
  const [stage, setStage] = useState(0);

  useEffect(() => {
    const timer = setInterval(() => setStage((s) => Math.min(s + 1, STAGES.length - 1)), STAGE_MS);
    return () => clearInterval(timer);
  }, []);

  return (
    <Card testID="loading">
      <View style={{ gap: spacing.sm }} accessibilityLiveRegion="polite">
        {STAGES.map((name, index) => (
          <Row key={name} style={{ flexWrap: 'nowrap', opacity: index <= stage ? 1 : 0.4 }}>
            {index === stage ? (
              <ActivityIndicator size="small" color={colors.primary} />
            ) : (
              <Icon
                name={index < stage ? 'checkmark-circle' : 'ellipse-outline'}
                color={colors.primary}
              />
            )}
            <AppText weight={index === stage ? 'semibold' : 'regular'}>{t(`plan.stages.${name}`)}</AppText>
          </Row>
        ))}
      </View>
    </Card>
  );
}
