// Crowd level as icon and text; the colour only repeats what they say (never colour only).
import { useTranslation } from 'react-i18next';

import { useTheme } from '@/theme';
import type { CrowdLevel } from '@/types';

import { EstimateTag } from './EstimateTag';
import { AppText, Icon, Row, type IconName } from './ui';

const ICONS: Record<CrowdLevel, IconName> = { Low: 'person', Medium: 'people', High: 'people-circle' };

export function CrowdBadge({ level, estimate }: { level: CrowdLevel; estimate?: boolean }) {
  const { t } = useTranslation();
  const { colors } = useTheme();
  const color = { Low: colors.crowdLow, Medium: colors.crowdMedium, High: colors.crowdHigh }[level];
  return (
    <Row>
      <Icon name={ICONS[level]} size={18} color={color} />
      <AppText variant="small" weight="semibold" color={color}>
        {t(`crowd.${level}`)}
      </AppText>
      {estimate ? <EstimateTag /> : null}
    </Row>
  );
}
