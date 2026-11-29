// Six priority sliders and the presets (Frontend Guide §7). The sum is always 1.
import { useTranslation } from 'react-i18next';
import { View } from 'react-native';

import { usePrefs } from '@/store/prefs';
import { spacing } from '@/theme';
import type { Weights } from '@/types';
import { localDigits } from '@/utils/format';
import {
  matchingPreset,
  PRESET_NAMES,
  presetWeights,
  setWeight,
  WEIGHT_KEYS,
  type PresetName,
  type WeightKey,
} from '@/utils/weights';

import { AppText, BottomSheet, Button, Chip, Row, SliderRow, type IconName } from './ui';

const KEY_ICONS: Record<WeightKey, IconName> = {
  time: 'clock-outline',
  cost: 'currency-inr',
  safety: 'shield-check-outline',
  crowd: 'account-group-outline',
  walk: 'walk',
  on_time: 'bus-clock',
};

const PRESET_ICONS: Record<PresetName, IconName> = {
  cheapest: 'currency-inr',
  fastest: 'lightning-bolt-outline',
  most_comfortable: 'sofa-outline',
  safest: 'shield-check-outline',
};

export interface WeightsEditorProps {
  value: Weights;
  onChange: (weights: Weights) => void;
  /** config.slider_presets; the Frontend Guide values until it answers. */
  presets?: Record<string, Weights> | null;
}

export function WeightsEditor({ value, onChange, presets }: WeightsEditorProps) {
  const { t } = useTranslation();
  const lang = usePrefs((s) => s.language);
  const active = matchingPreset(value, presets);
  return (
    <View style={{ gap: spacing.md }}>
      <Row>
        {PRESET_NAMES.map((name) => (
          <Chip
            key={name}
            testID={`preset-${name}`}
            icon={PRESET_ICONS[name]}
            label={t(`weights.presets.${name}`)}
            selected={active === name}
            onPress={() => onChange(presetWeights(name, presets))}
          />
        ))}
      </Row>
      <AppText variant="small" muted>
        {t('weights.hint')}
      </AppText>
      {WEIGHT_KEYS.map((key) => (
        <SliderRow
          key={key}
          testID={key}
          icon={KEY_ICONS[key]}
          label={t(`weights.keys.${key}`)}
          valueText={localDigits(`${Math.round(value[key] * 100)}%`, lang)}
          value={value[key]}
          onChange={(next) => onChange(setWeight(value, key, next))}
        />
      ))}
    </View>
  );
}

export function WeightsSheet({
  visible,
  onClose,
  onUseSaved,
  onDone,
  doneLabel,
  ...editor
}: WeightsEditorProps & {
  visible: boolean;
  onClose: () => void;
  onUseSaved?: () => void;
  /** What the main button does when it is more than closing (Results re-plans). */
  onDone?: () => void;
  doneLabel?: string;
}) {
  const { t } = useTranslation();
  return (
    <BottomSheet visible={visible} title={t('weights.title')} onClose={onClose}>
      <WeightsEditor {...editor} />
      {onUseSaved ? (
        <Button label={t('weights.useSaved')} variant="secondary" onPress={onUseSaved} testID="weights-saved" />
      ) : null}
      <Button label={doneLabel ?? t('common.done')} onPress={onDone ?? onClose} testID="weights-done" />
    </BottomSheet>
  );
}
