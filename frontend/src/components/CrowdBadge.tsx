// Crowd level as icon and text on its tinted badge; the colour only repeats what they say.
import { useTranslation } from 'react-i18next';

import type { BadgeTone } from '@/theme';
import type { CrowdLevel } from '@/types';

import { EstimateTag } from './EstimateTag';
import { Badge, Row, type IconName } from './ui';

const LOOK: Record<CrowdLevel, { tone: BadgeTone; icon: IconName }> = {
  Low: { tone: 'low', icon: 'account-outline' },
  Medium: { tone: 'medium', icon: 'account-multiple-outline' },
  High: { tone: 'high', icon: 'account-group-outline' },
};

export function CrowdBadge({ level, estimate }: { level: CrowdLevel; estimate?: boolean }) {
  const { t } = useTranslation();
  return (
    <Row>
      <Badge {...LOOK[level]} label={t(`crowd.${level}`)} />
      {estimate ? <EstimateTag /> : null}
    </Row>
  );
}
