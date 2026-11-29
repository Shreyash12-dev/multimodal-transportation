// The route map of S08: lines, stops and the two ends, with a legend that names the ends in text.
import { useMemo } from 'react';
import { useTranslation } from 'react-i18next';
import { View } from 'react-native';

import { RouteMap } from '@/maps/RouteMap';
import { radius, size, useTheme } from '@/theme';
import type { Journey } from '@/types';
import { routeGeometry } from '@/utils/route_geometry';

import { AppText, Card, Icon, Row, type IconName } from './ui';

function Legend({ icon, color, text }: { icon: IconName; color: string; text: string }) {
  return (
    <Row wrap={false}>
      <Icon name={icon} color={color} />
      <AppText variant="small" style={{ flexShrink: 1 }}>
        {text}
      </AppText>
    </Row>
  );
}

export function MapView({
  journey,
  startName,
  destinationName,
}: {
  journey: Journey;
  startName: string;
  destinationName: string;
}) {
  const { t } = useTranslation();
  const { colors } = useTheme();
  const geometry = useMemo(() => routeGeometry(journey), [journey]);
  const start = `${t('results.start')}: ${startName}`;
  const end = `${t('results.destination')}: ${destinationName}`;
  return (
    <Card testID="map-card">
      <View
        accessibilityLabel={t('route.map')}
        style={{ height: size.map, borderRadius: radius.control, overflow: 'hidden' }}
      >
        <RouteMap geometry={geometry} startLabel={start} endLabel={end} />
      </View>
      <Legend icon="circle-outline" color={colors.primary} text={start} />
      <Legend icon="circle" color={colors.secondary} text={end} />
    </Card>
  );
}
