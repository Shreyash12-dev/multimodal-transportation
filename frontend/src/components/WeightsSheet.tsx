// Six priority sliders and the presets (Frontend Guide §7). The sum is always 1.
import Slider from '@react-native-community/slider';
import { useTranslation } from 'react-i18next';
import { View } from 'react-native';

import { usePrefs } from '@/store/prefs';
import { spacing, TOUCH, useTheme } from '@/theme';
import type { Weights } from '@/types';
import { localDigits } from '@/utils/format';
import { matchingPreset, PRESET_NAMES, presetWeights, setWeight, WEIGHT_KEYS } from '@/utils/weights';

import { AppText, Button, Chip, Row, Sheet } from './ui';

export interface WeightsEditorProps {
  value: Weights;
  onChange: (weights: Weights) => void;
  /** config.slider_presets; the Frontend Guide values until it answers. */
  presets?: Record<string, Weights> | null;
}

export function WeightsEditor({ value, onChange, presets }: WeightsEditorProps) {
  const { t } = useTranslation();
  const { colors } = useTheme();
  const lang = usePrefs((s) => s.language);
  const active = matchingPreset(value, presets);
  return (
    <View style={{ gap: spacing.md }}>
      <Row>
        {PRESET_NAMES.map((name) => (
          <Chip
            key={name}
            testID={`preset-${name}`}
            label={t(`weights.presets.${name}`)}
            selected={active === name}
            onPress={() => onChange(presetWeights(name, presets))}
          />
        ))}
      </Row>
      <AppText variant="small" muted>
        {t('weights.hint')}
      </AppText>
      {WEIGHT_KEYS.map((key) => {
        const label = t(`weights.keys.${key}`);
        const percent = localDigits(`${Math.round(value[key] * 100)}%`, lang);
        return (
          <View key={key}>
            <Row style={{ justifyContent: 'space-between' }}>
              <AppText weight="semibold">{label}</AppText>
              <AppText testID={`weight-${key}`}>{percent}</AppText>
            </Row>
            <Slider
              testID={`slider-${key}`}
              accessibilityLabel={`${label} ${percent}`}
              style={{ width: '100%', height: TOUCH }}
              minimumValue={0}
              maximumValue={1}
              step={0.01}
              value={value[key]}
              // onValueChange also fires when the value is set from outside: ignore echoes of the current one.
              onValueChange={(next) => {
                if (Math.abs(next - value[key]) >= 0.005) onChange(setWeight(value, key, next));
              }}
              minimumTrackTintColor={colors.primary}
              maximumTrackTintColor={colors.border}
              thumbTintColor={colors.primary}
            />
          </View>
        );
      })}
    </View>
  );
}

export function WeightsSheet({
  visible,
  onClose,
  onUseSaved,
  ...editor
}: WeightsEditorProps & { visible: boolean; onClose: () => void; onUseSaved?: () => void }) {
  const { t } = useTranslation();
  return (
    <Sheet visible={visible} title={t('weights.title')} onClose={onClose}>
      <WeightsEditor {...editor} />
      {onUseSaved ? (
        <Button label={t('weights.useSaved')} variant="secondary" onPress={onUseSaved} testID="weights-saved" />
      ) : null}
      <Button label={t('common.done')} onPress={onClose} testID="weights-done" />
    </Sheet>
  );
}
