// S06: place search, "Use my location", "Pick on map" and recent places. Returns {name, lat, lon}.
import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { router, useLocalSearchParams } from 'expo-router';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { View } from 'react-native';

import { suggestPlaces } from '@/api/places';
import { EmptyOrErrorState } from '@/components/EmptyOrErrorState';
import { errorText } from '@/components/errorText';
import { PermissionDialog } from '@/components/PermissionDialogs';
import { AppText, Button, Card, Header, ListItem, Screen, SearchBar, SkeletonList, type IconName } from '@/components/ui';
import { useConfig } from '@/hooks/useConfig';
import { useDebounced } from '@/hooks/useDebounced';
import { useMyLocation } from '@/hooks/useMyLocation';
import { usePermission } from '@/hooks/usePermission';
import { MapPicker } from '@/maps/MapPicker';
import { usePlan, type PickTarget } from '@/store/plan';
import { usePrefs } from '@/store/prefs';
import { spacing, useTheme } from '@/theme';
import type { LatLon, PlaceValue } from '@/types';
import { cityOf, detectCity, FALLBACK_CITIES } from '@/utils/geo';
import { currentPoint } from '@/utils/location';

type Notice = 'outsideArea' | 'locationDenied' | 'locationFailed' | null;

/** An icon for the kind of place the gazetteer returns. */
const KIND_ICONS: Record<string, IconName> = {
  college: 'school-outline',
  station: 'train',
  saved: 'star-outline',
};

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

  const origin = usePlan((s) => s.origin);
  const destination = usePlan((s) => s.destination);
  const cities = config.data?.cities ?? FALLBACK_CITIES;
  // The other end of the trip says which city is meant, before the phone's position.
  const other = target === 'origin' ? destination : origin;
  const current = target === 'origin' ? origin : destination;
  const city = detectCity([other, location.point, current], cities);
  // Search and map lean towards the phone when it is in that city, else towards the other end.
  const near = [location.point, other].find((p) => p && cityOf(p, cities) === city) ?? null;
  const q = useDebounced(query.trim(), 350);
  const results = useQuery({
    queryKey: ['places', q, lang, near?.lat.toFixed(3), near?.lon.toFixed(3)],
    queryFn: () => suggestPlaces(q, lang, near),
    enabled: q.length >= 2,
    placeholderData: keepPreviousData,
    staleTime: 5 * 60_000,
  });

  const leave = () => {
    if (router.canGoBack()) router.back();
    else router.replace('/plan');
  };

  const done = (place: PlaceValue | null) => {
    usePlan.getState().pickPlace(target, place);
    leave();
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
  const noticeText =
    notice === 'outsideArea' ? t('errors.outsideArea') : notice ? t(`places.${notice}`) : null;
  const noticeLine = noticeText ? (
    <AppText color={colors.danger} accessibilityLiveRegion="polite" testID="place-notice">
      {noticeText}
    </AppText>
  ) : null;

  if (mapOpen) {
    const cityCenter = (cities.find((c) => c.city === city) ?? cities[0]!).center;
    const center = pin ?? near ?? cityCenter;
    return (
      <View style={{ flex: 1, backgroundColor: colors.background }}>
        <Header title={t('places.pickOnMap')} onBack={() => setMapOpen(false)} />
        <View style={{ flex: 1, padding: spacing.lg, gap: spacing.md }}>
          <AppText muted>{t('places.mapHint')}</AppText>
          <MapPicker
            center={center}
            pin={pin}
            onPick={(point) => {
              setPin(point);
              setNotice(cityOf(point, cities) ? null : 'outsideArea');
            }}
          />
          {noticeLine}
          <Button
            label={t('places.usePoint')}
            variant="cta"
            onPress={confirmPin}
            disabled={!pin || notice === 'outsideArea'}
            testID="use-point"
          />
        </View>
      </View>
    );
  }

  return (
    <Screen testID="places" header={<Header title={title} onBack={leave} />}>
      <SearchBar
        testID="place-search"
        label={t('places.search')}
        value={query}
        onChangeText={(text) => {
          setQuery(text);
          setNotice(null);
        }}
        autoFocus
      />
      {noticeLine}
      {notice === 'locationDenied' && permission.openSettings ? (
        <Button label={t('common.openSettings')} variant="ghost" onPress={permission.openSettings} />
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
            <>
            {city && !results.data.items.some((item) => item.city === city) ? (
              <AppText testID="place-other-city" variant="small">
                {t('places.otherCity', { city: cities.find((c) => c.city === city)?.name ?? city })}
              </AppText>
            ) : null}
            <Card>
              {results.data.items.map((item) => (
                <ListItem
                  key={`${item.name}-${item.lat}-${item.lon}`}
                  testID="place-result"
                  icon={KIND_ICONS[item.kind] ?? 'map-marker-outline'}
                  title={item.name}
                  subtitle={cities.find((c) => c.city === item.city)?.name}
                  onPress={() => done({ name: item.name, lat: item.lat, lon: item.lon })}
                />
              ))}
            </Card>
            </>
          ) : (
            <EmptyOrErrorState
              testID="place-empty"
              illustration="search"
              title={t('places.noResults', { query: q })}
            />
          )
        ) : (
          <SkeletonList testID="place-loading" />
        )
      ) : null}

      <Card>
        <ListItem
          testID="use-my-location"
          icon="crosshairs-gps"
          title={t('places.useMyLocation')}
          subtitle={locating ? t('plan.locationChecking') : undefined}
          onPress={() => void chooseMyLocation()}
        />
        <ListItem
          testID="pick-on-map"
          icon="map-outline"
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
            <ListItem
              key={`${place.lat}-${place.lon}`}
              testID="recent-place"
              icon="history"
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
