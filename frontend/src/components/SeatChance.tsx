// The chance of getting a seat: a model estimate, labelled wherever it is shown (CLAUDE.md rule 9).
import { useTranslation } from 'react-i18next';

import { usePrefs } from '@/store/prefs';
import { useTheme } from '@/theme';
import { formatPercent } from '@/utils/format';

import { EstimateTag } from './EstimateTag';
import { AppText, Icon, Row } from './ui';

export function SeatChance({ value }: { value: number }) {
  const { t } = useTranslation();
  const { colors } = useTheme();
  const lang = usePrefs((s) => s.language);
  return (
    <Row testID="seat-chance">
      <Row wrap={false} style={{ flexShrink: 1 }}>
        <Icon name="seat-passenger" color={colors.textMuted} />
        <AppText variant="small" numeric style={{ flexShrink: 1 }}>
          {t('results.seatChance', { percent: formatPercent(value, lang) })}
        </AppText>
      </Row>
      <EstimateTag />
    </Row>
  );
}
