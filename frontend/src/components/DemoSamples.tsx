// The web demo's sample trips on the Plan screen: picking one sets its sentence, start and language. The
// user then sends it like any typed request.
import { useTranslation } from 'react-i18next';
import { View } from 'react-native';

import { SAMPLE_TRIPS, type SampleTrip } from '@/demo/samples';
import { LANGUAGE_NAMES } from '@/i18n/content';
import { usePlan } from '@/store/plan';
import { usePrefs } from '@/store/prefs';
import { spacing } from '@/theme';
import { CITY_STARTS, FALLBACK_CITIES } from '@/utils/geo';

import { AppText, Chip } from './ui';

export function DemoSamples({ onPick }: { onPick?: () => void }) {
  const { t } = useTranslation();
  const text = usePlan((s) => s.text);

  const pick = (trip: SampleTrip) => {
    const plan = usePlan.getState();
    plan.pickPlace('destination', null);
    // The city's own start, so the trip does not depend on what was chosen before.
    usePlan.setState({ origin: CITY_STARTS[trip.city] });
    plan.setText(trip.text);
    usePrefs.getState().setLanguage(trip.language);
    onPick?.();
  };

  return (
    <View testID="demo-samples" style={{ gap: spacing.sm }}>
      <AppText variant="small" weight="semibold">
        {t('demo.samples')}
      </AppText>
      <AppText variant="caption" muted>
        {t('demo.samplesNote')}
      </AppText>
      {SAMPLE_TRIPS.map((trip) => (
        <View key={trip.id} style={{ gap: spacing.xxs }}>
          <AppText variant="caption" muted>
            {`${FALLBACK_CITIES.find((c) => c.city === trip.city)!.name} · ${LANGUAGE_NAMES[trip.language]}`}
          </AppText>
          <Chip
            testID={`sample-${trip.id}`}
            block
            icon="message-text-outline"
            selected={text === trip.text}
            label={trip.text}
            onPress={() => pick(trip)}
          />
        </View>
      ))}
    </View>
  );
}
