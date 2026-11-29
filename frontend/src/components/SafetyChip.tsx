// The safety score out of 100 (100 is safest). Always an estimate (Frontend Guide §6).
import { useTranslation } from 'react-i18next';

import { usePrefs } from '@/store/prefs';
import { localDigits } from '@/utils/format';

import { EstimateTag } from './EstimateTag';
import { Row, Tag } from './ui';

export function SafetyChip({ score }: { score: number }) {
  const { t } = useTranslation();
  const lang = usePrefs((s) => s.language);
  const value = localDigits(`${Math.round(score * 100)}/100`, lang);
  return (
    <Row>
      <Tag icon="shield-check-outline" label={`${t('route.safety')} ${value}`} />
      <EstimateTag />
    </Row>
  );
}
