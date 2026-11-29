// A journey at a glance: each leg's mode (and route), with how long it takes.
import { Fragment } from 'react';
import { useTranslation } from 'react-i18next';

import { usePrefs } from '@/store/prefs';
import { size, useTheme } from '@/theme';
import type { Leg } from '@/types';
import { formatMinutes, legMinutes } from '@/utils/format';
import { legTimeIsEstimate } from '@/utils/results';

import { Icon, ModeBadge, Row } from './ui';

export function ModeStrip({ legs, warnings = [] }: { legs: readonly Leg[]; warnings?: readonly string[] }) {
  const { t } = useTranslation();
  const lang = usePrefs((s) => s.language);
  const { colors } = useTheme();
  return (
    <Row>
      {legs.map((leg, index) => {
        const estimate = legTimeIsEstimate(leg, warnings);
        const duration = formatMinutes(legMinutes(leg), lang);
        const shown = estimate ? `~${duration}` : duration;
        const route = leg.route_short_name;
        const spoken = [t(`modes.${leg.mode}`), route, duration, estimate ? t('common.estimateLong') : null];
        return (
          <Fragment key={leg.leg_id}>
            {index > 0 ? <Icon name="chevron-right" size={size.iconSm} color={colors.textMuted} /> : null}
            <ModeBadge
              mode={leg.mode}
              routeId={leg.route_id}
              label={route ? `${route} · ${shown}` : shown}
              accessibilityLabel={spoken.filter(Boolean).join(', ')}
            />
          </Fragment>
        );
      })}
    </Row>
  );
}
