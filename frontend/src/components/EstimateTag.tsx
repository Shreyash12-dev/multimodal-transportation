// Every estimate carries a visible tag (Frontend Guide §1 rule 3): icon and text.
import { useTranslation } from 'react-i18next';

import { Badge } from './ui';

export function EstimateTag({ label }: { label?: string }) {
  const { t } = useTranslation();
  return (
    <Badge
      tone="estimate"
      icon="approximately-equal"
      label={label ?? t('common.estimate')}
      accessibilityLabel={label ?? t('common.estimateLong')}
    />
  );
}
