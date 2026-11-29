// "How we estimated this" (Frontend Guide §6): model_versions of the journey in plain words. A model trained
// on simulated data says so and is never presented as accurate (CLAUDE.md rule 11).
import { useTranslation } from 'react-i18next';
import { View } from 'react-native';

import { spacing } from '@/theme';
import { modelLabel } from '@/utils/model_labels';

import { AppText, BottomSheet, Card } from './ui';

const MODELS = ['crowd', 'delay', 'eta', 'safety', 'lastmile', 'fare', 'rank'] as const;

export function ModelSheet({
  visible,
  onClose,
  versions,
}: {
  visible: boolean;
  onClose: () => void;
  versions?: Record<string, string> | null;
}) {
  const { t } = useTranslation();
  const entries = Object.entries(versions ?? {});
  return (
    <BottomSheet visible={visible} title={t('route.howEstimated')} onClose={onClose}>
      {entries.length === 0 ? <AppText muted>{t('models.none')}</AppText> : null}
      {entries.map(([name, version]) => {
        const known = MODELS.find((m) => m === name);
        const label = modelLabel(version);
        return (
          <Card key={name} testID={`model-${name}`}>
            <View style={{ gap: spacing.xs }}>
              <AppText weight="semibold">{t(`models.${known ?? 'other'}`)}</AppText>
              <AppText variant="small">{t(label.key)}</AppText>
              {label.simulated ? <AppText variant="small">{t('model.simulated')}</AppText> : null}
              <AppText variant="caption" muted>
                {version}
              </AppText>
            </View>
          </Card>
        );
      })}
    </BottomSheet>
  );
}
