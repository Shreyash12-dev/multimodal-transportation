// The top of Results: what was asked for. Only what the app itself sent can be shown: the response does not
// carry the limits it understood from typed or spoken words.
import { useTranslation } from 'react-i18next';
import { View } from 'react-native';

import { usePrefs } from '@/store/prefs';
import { spacing } from '@/theme';
import type { FinalResponse, OrchestratorInput, Weights } from '@/types';
import { formatDistance, formatInr, formatTime } from '@/utils/format';
import { matchingPreset } from '@/utils/weights';

import { AppText, Chip, Row } from './ui';

export function ResultsSummary({
  request,
  response,
  destinationName,
  presets,
}: {
  request: OrchestratorInput | null;
  response: FinalResponse;
  destinationName: string;
  presets?: Record<string, Weights> | null;
}) {
  const { t } = useTranslation();
  const lang = usePrefs((s) => s.language);
  const form = request?.form;
  const limits = form?.constraints;
  const weights = request?.ui_overrides?.weights;
  const preset = weights ? matchingPreset(weights, presets) : null;
  const words = request?.input_type === 'voice' ? response.transcript : request?.text;

  return (
    <View testID="summary" style={{ gap: spacing.sm }}>
      {words ? (
        <AppText variant="small" muted>
          {t('results.asked', { text: words })}
        </AppText>
      ) : null}
      <Row>
        {form ? (
          <Chip icon="map-marker-outline" label={t('results.to', { place: destinationName })} />
        ) : null}
        {limits?.max_cost_inr != null ? (
          <Chip
            testID="summary-budget"
            icon="cash"
            label={t('chips.budgetValue', { value: formatInr(limits.max_cost_inr, lang) })}
          />
        ) : null}
        {limits?.arrive_by ? (
          <Chip
            testID="summary-arrive"
            icon="clock-outline"
            label={t('chips.arriveByValue', { value: formatTime(limits.arrive_by, lang) })}
          />
        ) : null}
        {limits?.max_walk_m != null ? (
          <Chip
            testID="summary-walk"
            icon="walk"
            label={t('chips.maxWalkValue', { value: formatDistance(limits.max_walk_m, lang) })}
          />
        ) : null}
        {weights ? (
          <Chip
            testID="summary-weights"
            icon="tune-variant"
            label={t('weights.buttonSet', {
              name: preset ? t(`weights.presets.${preset}`) : t('weights.custom'),
            })}
          />
        ) : null}
      </Row>
    </View>
  );
}
