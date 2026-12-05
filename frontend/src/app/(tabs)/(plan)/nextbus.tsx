// S09 Next-bus advisor: the next buses and the backend's advice to take this one or wait. A sheet over
// Results or Route detail with its own route.
import { router, useLocalSearchParams } from 'expo-router';
import { useTranslation } from 'react-i18next';

import { WEB_DEMO } from '@/api/config';
import { CrowdBadge } from '@/components/CrowdBadge';
import { EmptyOrErrorState } from '@/components/EmptyOrErrorState';
import { EstimateTag } from '@/components/EstimateTag';
import { useAdviceTitle } from '@/components/NextBusStrip';
import { ScheduleTag } from '@/components/ScheduleTag';
import { SeatChance } from '@/components/SeatChance';
import { AppText, Button, Card, Row, SheetScreen, showToast } from '@/components/ui';
import { SAMPLE_NOW } from '@/demo/samples';
import { useConfig } from '@/hooks/useConfig';
import { isScheduleBased, nextBusReasonText } from '@/i18n/codes';
import { usePlan } from '@/store/plan';
import { usePrefs } from '@/store/prefs';
import type { NextBusAdvice } from '@/types';
import { formatMinutes, formatPercent, formatTime } from '@/utils/format';

const SHOWN = 4;

function Advice({
  advice,
  warnings,
  showOnTime,
}: {
  advice: NextBusAdvice;
  warnings: readonly string[];
  showOnTime: boolean;
}) {
  const { t } = useTranslation();
  const lang = usePrefs((s) => s.language);
  const title = useAdviceTitle(advice, warnings);
  return (
    <Card testID="next-bus-decision" selected>
      <AppText variant="heading" accessibilityLiveRegion="polite">
        {title}
      </AppText>
      <AppText>{nextBusReasonText(advice.reason_code, t)}</AppText>
      {showOnTime && advice.p_on_time_if_wait != null ? (
        <Row testID="if-wait">
          <AppText variant="small" numeric style={{ flexShrink: 1 }}>
            {t('nextbus.ifWait', { percent: formatPercent(advice.p_on_time_if_wait, lang) })}
          </AppText>
          <EstimateTag />
        </Row>
      ) : null}
      {isScheduleBased(advice.reason_code, warnings) ? <ScheduleTag /> : null}
    </Card>
  );
}

export default function NextBus() {
  const { t } = useTranslation();
  const { from } = useLocalSearchParams<{ from?: string }>();
  const lang = usePrefs((s) => s.language);
  const response = usePlan((s) => s.lastResults);
  const requested = usePlan((s) => s.lastResultsRequest?.now);
  const config = useConfig();

  const close = () => (router.canGoBack() ? router.back() : router.replace('/results'));
  const advice = response?.next_bus_advice;

  if (!response || !advice) {
    return (
      <SheetScreen testID="nextbus" title={t('nextbus.title')} onClose={close}>
        <EmptyOrErrorState icon="bus-clock" title={t('nextbus.none')} />
      </SheetScreen>
    );
  }

  const warnings = response.warnings ?? [];
  // A web demo sample counts its minutes from the moment it was recorded for.
  const city = response.recommendations?.[0]?.journey.city;
  const askedAt = WEB_DEMO && city ? SAMPLE_NOW[city] : requested;
  const buses = advice.buses.slice(0, SHOWN);
  const next = buses[1];
  const stop = buses[0]?.stop_name;
  const best = response.recommendations?.[0]?.journey.journey_id;
  const wait = advice.decision === 'wait';

  const takeThis = () => {
    // From the route screen it is already underneath.
    if (from === 'route' || !best) close();
    else router.replace(`/route/${best}`);
  };
  const waitForNext = () => {
    if (!next) return;
    showToast(t('nextbus.waiting', { time: formatMinutes(next.arrives_in_min, lang) }));
    close();
  };

  const take = (
    <Button
      key="take"
      testID="take-bus"
      label={t('nextbus.takeNow')}
      icon="bus"
      variant={wait ? 'secondary' : 'cta'}
      onPress={takeThis}
    />
  );
  const later = (
    <Button
      key="wait"
      testID="wait-bus"
      label={t('nextbus.waitNext')}
      icon="timer-sand"
      variant={wait ? 'cta' : 'secondary'}
      disabled={!next}
      onPress={waitForNext}
    />
  );

  return (
    <SheetScreen
      testID="nextbus"
      title={t('nextbus.title')}
      onClose={close}
      // The advised action comes first.
      footer={<>{wait ? [later, take] : [take, later]}</>}
    >
      <Advice advice={advice} warnings={warnings} showOnTime={config.data?.show_p_on_time === true} />
      {stop ? (
        <AppText variant="small" muted>
          {t('nextbus.at', { stop })}
        </AppText>
      ) : null}
      {buses.map((bus) => (
        <Card key={bus.trip_id} testID="bus">
          <Row style={{ justifyContent: 'space-between' }}>
            <AppText weight="semibold">
              {bus.route_short_name
                ? t('nextbus.busName', { route: bus.route_short_name })
                : t('modes.bus')}
            </AppText>
            <AppText weight="semibold" numeric>
              {t('nextbus.arrivesIn', { time: formatMinutes(bus.arrives_in_min, lang) })}
            </AppText>
          </Row>
          <CrowdBadge level={bus.crowd_level} estimate />
          <SeatChance value={bus.seat_chance} />
        </Card>
      ))}
      {askedAt ? (
        <AppText variant="caption" muted numeric>
          {t('nextbus.countedFrom', { time: formatTime(askedAt, lang) })}
        </AppText>
      ) : null}
    </SheetScreen>
  );
}
