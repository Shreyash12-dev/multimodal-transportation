// Next-bus advice made from the timetable, not from live bus positions (Frontend Guide §8).
import { useTranslation } from 'react-i18next';

import { Badge } from './ui';

export function ScheduleTag() {
  const { t } = useTranslation();
  return <Badge tone="estimate" icon="calendar-clock" label={t('nextbus.schedule')} />;
}
