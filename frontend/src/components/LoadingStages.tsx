// "Understanding, Finding routes, Scoring, Ranking" while /v1/plan runs. The call reports no progress, so
// the stages advance by time and stay on the last one until the answer arrives.
import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { View } from 'react-native';
import Animated, {
  cancelAnimation,
  FadeInDown,
  useAnimatedStyle,
  useReducedMotion,
  useSharedValue,
  withRepeat,
  withTiming,
} from 'react-native-reanimated';

import { motion, radius, size, spacing, useTheme } from '@/theme';

import { AppText, Card, Icon, type IconName } from './ui';

export const STAGES = ['understanding', 'routes', 'scoring', 'ranking'] as const;
const ICONS: Record<(typeof STAGES)[number], IconName> = {
  understanding: 'message-text-outline',
  routes: 'map-search-outline',
  scoring: 'tune-variant',
  ranking: 'format-list-numbered',
};
const STAGE_MS = 450;

/** The icon of the running stage breathes. */
function StageIcon({ name, state }: { name: IconName; state: 'done' | 'running' | 'waiting' }) {
  const { colors } = useTheme();
  const reduced = useReducedMotion();
  const scale = useSharedValue(1);
  const running = state === 'running';

  useEffect(() => {
    if (running && !reduced) scale.value = withRepeat(withTiming(1.15, { duration: motion.slow }), -1, true);
    return () => {
      cancelAnimation(scale);
      scale.value = 1;
    };
  }, [running, reduced, scale]);

  const animated = useAnimatedStyle(() => ({ transform: [{ scale: scale.value }] }));
  const look = {
    done: { bg: colors.primary, fg: colors.onPrimary, icon: 'check' as IconName },
    running: { bg: colors.accent, fg: colors.onAccent, icon: name },
    waiting: { bg: colors.sunken, fg: colors.textMuted, icon: name },
  }[state];
  return (
    <Animated.View
      style={[
        {
          width: size.iconXl,
          height: size.iconXl,
          borderRadius: radius.control,
          backgroundColor: look.bg,
          alignItems: 'center',
          justifyContent: 'center',
        },
        animated,
      ]}
    >
      <Icon name={look.icon} color={look.fg} />
    </Animated.View>
  );
}

function ProgressBar({ fraction }: { fraction: number }) {
  const { colors } = useTheme();
  const animated = useAnimatedStyle(() => ({
    width: withTiming(`${fraction * 100}%`, { duration: motion.slow }),
  }));
  return (
    <View style={{ height: size.progress, borderRadius: radius.bar, backgroundColor: colors.sunken }}>
      <Animated.View
        style={[{ height: size.progress, borderRadius: radius.bar, backgroundColor: colors.primary }, animated]}
      />
    </View>
  );
}

export function LoadingStages() {
  const { t } = useTranslation();
  const [stage, setStage] = useState(0);

  useEffect(() => {
    const timer = setInterval(() => setStage((s) => Math.min(s + 1, STAGES.length - 1)), STAGE_MS);
    return () => clearInterval(timer);
  }, []);

  return (
    <Animated.View entering={FadeInDown.duration(motion.base)}>
      <Card testID="loading" raised>
        <ProgressBar fraction={(stage + 1) / (STAGES.length + 1)} />
        <View style={{ gap: spacing.md }} accessibilityLiveRegion="polite" accessibilityRole="progressbar">
          {STAGES.map((name, index) => (
            <View key={name} style={{ flexDirection: 'row', alignItems: 'center', gap: spacing.md }}>
              <StageIcon name={ICONS[name]} state={index < stage ? 'done' : index === stage ? 'running' : 'waiting'} />
              <AppText weight={index === stage ? 'semibold' : 'regular'} muted={index > stage} style={{ flex: 1 }}>
                {t(`plan.stages.${name}`)}
              </AppText>
            </View>
          ))}
        </View>
      </Card>
    </Animated.View>
  );
}
