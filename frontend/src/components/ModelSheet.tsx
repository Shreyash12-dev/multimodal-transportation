// "How we estimated this" (Frontend Guide §6): model_versions of the journey in plain words: what each number
// is, whether a rule or a learned model produced it, and the version. A model trained on simulated data says
// so and is never presented as accurate (CLAUDE.md rule 11).
import { useTranslation } from 'react-i18next';
import { View } from 'react-native';

import { spacing } from '@/theme';
import { modelLabel, type ModelKind } from '@/utils/model_labels';

import { AppText, Badge, BottomSheet, Card, Row, type IconName } from './ui';

const MODELS = ['crowd', 'delay', 'eta', 'safety', 'lastmile', 'fare', 'rank'] as const;
const KIND_ICONS: Record<ModelKind, IconName> = {
  rule: 'function-variant',
  learned: 'brain',
  unknown: 'approximately-equal',
};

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
  // The order the models are listed in, then any the app does not know.
  const order = (name: string) => {
    const at = MODELS.findIndex((m) => m === name);
    return at < 0 ? MODELS.length : at;
  };
  const entries = Object.entries(versions ?? {}).sort((a, b) => order(a[0]) - order(b[0]));
  return (
    <BottomSheet visible={visible} title={t('route.howEstimated')} onClose={onClose}>
      <AppText muted>{t(entries.length === 0 ? 'models.none' : 'models.intro')}</AppText>
      {entries.map(([name, version]) => {
        const known = MODELS.find((m) => m === name);
        const label = modelLabel(version);
        return (
          <Card key={name} testID={`model-${name}`}>
            <View style={{ gap: spacing.xs }}>
              <AppText weight="semibold">{t(`models.${known ?? 'other'}`)}</AppText>
              <AppText variant="small" muted>
                {t(`models.about.${known ?? 'other'}`)}
              </AppText>
            </View>
            <Row>
              <Badge tone="estimate" icon={KIND_ICONS[label.kind]} label={t(label.key)} />
              {label.simulated ? (
                <Badge tone="medium" icon="alert-outline" label={t('model.simulated')} />
              ) : null}
            </Row>
            <AppText variant="caption" muted>
              {version}
            </AppText>
          </Card>
        );
      })}
    </BottomSheet>
  );
}
