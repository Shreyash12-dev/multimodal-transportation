// S06: place search, "Use my location", "Pick on map" and recent places. Returns {name, lat, lon}.
import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { router, Stack, useLocalSearchParams } from 'expo-router';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Pressable, View } from 'react-native';

import { suggestPlaces } from '@/api/places';
import { EmptyOrErrorState } from '@/components/EmptyOrErrorState';
import { errorText } from '@/components/errorText';
import { PermissionDialog } from '@/components/PermissionDialogs';
import { AppText, Button, Card, Field, Icon, Screen, type IconName } from '@/components/ui';
import { useConfig } from '@/hooks/useConfig';
import { useDebounced } from '@/hooks/useDebounced';
import { useMyLocation } from '@/hooks/useMyLocation';
import { usePermission } from '@/hooks/usePermission';
import { MapPicker } from '@/maps/MapPicker';
import { usePlan, type PickTarget } from '@/store/plan';
import { usePrefs } from '@/store/prefs';
import { spacing, TOUCH, useTheme } from '@/theme';
import { fontFamily } from '@/theme/fonts';
import type { LatLon, PlaceValue } from '@/types';
import { cityOf, FALLBACK_CITIES } from '@/utils/geo';
import { currentPoint } from '@/utils/location';

type Notice = 'outsideArea' | 'locationDenied' | 'locationFailed' | null;

export default function Places() {
  const { t } = useTranslation();
  const { colors } = useTheme();
  const params = useLocalSearchParams<{ target?: string }>();
  const target: PickTarget = params.target === 'origin' ? 'origin' : 'destination';
  const lang = usePrefs((s) => s.language);
  const recent = usePlan((s) => s.recentPlaces);
  const config = useConfig();
  const location = useMyLocation();
  const permission = usePermission('location');
  const [query, setQuery] = useState('');
  const [mapOpen, setMapOpen] = useState(false);
  const [pin, setPin] = useState<LatLon | null>(null);
  const [notice, setNotice] = useState<Notice>(null);
  const [asking, setAsking] = useState(false);
  const [locating, setLocating] = useState(false);

  const cities = config.data?.cities ?? FALLBACK_CITIES;
  const near = location.point && cityOf(location.point, cities) ? location.point : null;
  const q = useDebounced(query.trim(), 350);
  const results = useQuery({
    queryKey: ['places', q, lang, near?.lat.toFixed(3), near?.lon.toFixed(3)],
    queryFn: () => suggestPlaces(q, lang, near),
    enabled: q.length >= 2,
    placeholderData: keepPreviousData,
    staleTime: 5 * 60_000,
  });

  const done = (place: PlaceValue | null) => {
    usePlan.getState().pickPlace(target, place);
    if (router.canGoBack()) router.back();
    else router.replace('/plan');
  };

  const locate = async () => {
    setNotice(null);
    setLocating(true);
    const point = await currentPoint();
    setLocating(false);
    if (!point) return setNotice('locationFailed');
    if (!cityOf(point, cities)) return setNotice('outsideArea');
    // As the start, "My location" stays live; as a destination it is the point itself.
    done(target === 'origin' ? null : { name: t('plan.myLocation'), ...point });
  };

  const chooseMyLocation = async () => {
    if (permission.state === 'granted') return locate();
    if (permission.state === 'undetermined') return setAsking(true);
    setNotice('locationDenied');
  };

  const confirmPin = () => {
    if (!pin) return;
    if (!cityOf(pin, cities)) return setNotice('outsideArea');
    done({ name: `${t('places.pinned')} (${pin.lat.toFixed(4)}, ${pin.lon.toFixed(4)})`, ...pin });
  };

  const title = t(target === 'origin' ? 'places.titleOrigin' : 'places.titleDestination');
  const header = (
    <Stack.Screen options={{ title, headerTitleStyle: { fontFamily: fontFamily(title, 'semibold') } }} />
  );
  const noticeText =
    notice === 'outsideArea' ? t('errors.outsideArea') : notice ? t(`places.${notice}`) : null;

  if (mapOpen) {
    const center = pin ?? near ?? cities[0]!.center;
    return (
      <View style={{ flex: 1, padding: spacing.md, gap: spacing.sm, backgroundColor: colors.background }}>
        {header}
        <AppText muted>{t('places.mapHint')}</AppText>
        <MapPicker
          center={center}
          pin={pin}
          onPick={(point) => {
            setPin(point);
            setNotice(cityOf(point, cities) ? null : 'outsideArea');
          }}
        />
        {noticeText ? (
          <AppText color={colors.danger} accessibilityLiveRegion="polite" testID="place-notice">
            {noticeText}
          </AppText>
        ) : null}
        <Button
          label={t('places.usePoint')}
          onPress={confirmPin}
          disabled={!pin || notice === 'outsideArea'}
          testID="use-point"
        />
        <Button label={t('common.back')} variant="text" onPress={() => setMapOpen(false)} />
      </View>
    );
  }

  return (
    <Screen testID="places" edges={['left', 'right']}>
      {header}
      <Field
        testID="place-search"
        label={t('places.search')}
        value={query}
        onChangeText={(text) => {
          setQuery(text);
          setNotice(null);
        }}
        autoFocus
        autoCorrect={false}
        returnKeyType="search"
      />
      {noticeText ? (
        <AppText color={colors.danger} accessibilityLiveRegion="polite" testID="place-notice">
          {noticeText}
        </AppText>
      ) : null}
      {notice === 'locationDenied' && permission.openSettings ? (
        <Button label={t('common.openSettings')} variant="text" onPress={permission.openSettings} />
      ) : null}

      {query.trim().length >= 2 ? (
        results.isError ? (
          <EmptyOrErrorState
            title={t('places.searchFailed')}
            message={errorText(results.error, t, lang)}
            actions={[{ label: t('common.retry'), onPress: () => void results.refetch() }]}
          />
        ) : results.data ? (
          results.data.items.length ? (
            <Card>
              {results.data.items.map((item) => (
                <PlaceRow
                  key={`${item.name}-${item.lat}-${item.lon}`}
                  testID="place-result"
                  icon="location"
                  title={item.name}
                  subtitle={cities.find((c) => c.city === item.city)?.name}
                  onPress={() => done({ name: item.name, lat: item.lat, lon: item.lon })}
                />
              ))}
            </Card>
          ) : (
            <AppText muted testID="place-empty">
              {t('places.noResults', { query: q })}
            </AppText>
          )
        ) : (
          <AppText muted>{t('common.loading')}</AppText>
        )
      ) : null}

      <Card>
        <PlaceRow
          testID="use-my-location"
          icon="locate"
          title={t('places.useMyLocation')}
          subtitle={locating ? t('plan.locationChecking') : undefined}
          onPress={() => void chooseMyLocation()}
        />
        <PlaceRow
          testID="pick-on-map"
          icon="map"
          title={t('places.pickOnMap')}
          onPress={() => {
            setNotice(null);
            setMapOpen(true);
          }}
        />
      </Card>

      {recent.length ? (
        <Card>
          <AppText variant="heading">{t('places.recent')}</AppText>
          {recent.map((place) => (
            <PlaceRow
              key={`${place.lat}-${place.lon}`}
              testID="recent-place"
              icon="time"
              title={place.name}
              onPress={() => done(place)}
            />
          ))}
        </Card>
      ) : null}

      <PermissionDialog
        kind="location"
        visible={asking}
        onClose={() => setAsking(false)}
        onAllow={() => {
          setAsking(false);
          void permission.request().then((state) => {
            if (state === 'granted') void locate();
            else setNotice('locationDenied');
          });
        }}
      />
    </Screen>
  );
}

function PlaceRow({
  icon,
  title,
  subtitle,
  onPress,
  testID,
}: {
  icon: IconName;
  title: string;
  subtitle?: string;
  onPress: () => void;
  testID: string;
}) {
  const { colors } = useTheme();
  return (
    <Pressable
      testID={testID}
      onPress={onPress}
      accessibilityRole="button"
      accessibilityLabel={subtitle ? `${title}, ${subtitle}` : title}
      style={({ pressed }) => ({
        minHeight: TOUCH,
        flexDirection: 'row',
        alignItems: 'center',
        gap: spacing.sm,
        opacity: pressed ? 0.6 : 1,
      })}
    >
      <Icon name={icon} color={colors.primary} />
      <View style={{ flex: 1 }}>
        <AppText>{title}</AppText>
        {subtitle ? (
          <AppText variant="small" muted>
            {subtitle}
          </AppText>
        ) : null}
      </View>
    </Pressable>
  );
}
