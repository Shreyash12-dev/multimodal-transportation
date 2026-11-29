// The top of Results: what was asked for. Only what the app itself sent can be shown: the response does not
// carry the limits it understood from typed or spoken words.
import { useTranslation } from 'react-i18next';
import { View } from 'react-native';

import { useDistance, usePrefs } from '@/store/prefs';
import { spacing } from '@/theme';
import type { FinalResponse, OrchestratorInput, Weights } from '@/types';
import { formatInr, formatTime } from '@/utils/format';
import { matchingPreset } from '@/utils/weights';

import { AppText, Button, Chip, Row } from './ui';

export function ResultsSummary({
  request,
  response,
  destinationName,
  presets,
  onEditWords,
}: {
  request: OrchestratorInput | null;
  response: FinalResponse;
  destinationName: string;
  presets?: Record<string, Weights> | null;
  /** A spoken request: open the words as text, to correct what was misheard. */
  onEditWords?: (words: string) => void;
}) {
  const { t } = useTranslation();
  const lang = usePrefs((s) => s.language);
  const distance = useDistance();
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
      {words && request?.input_type === 'voice' && onEditWords ? (
        <Button
          testID="edit-transcript"
          label={t('voice.correct')}
          icon="pencil-outline"
          variant="secondary"
          onPress={() => onEditWords(words)}
        />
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
            label={t('chips.maxWalkValue', { value: distance(limits.max_walk_m) })}
          />
        ) : null}
        {request?.ui_overrides?.night_mode ? (
          <Chip testID="summary-night" icon="weather-night" label={t('night.on_chip')} />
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
