// Hold to talk, with a waveform. A short tap starts and the next tap stops (for screen readers and
// long sentences). Stops by itself before the backend's 30 s limit.
import { useCallback, useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { View } from 'react-native';

import { useRecorder } from '@/hooks/useRecorder';
import { radius, size, spacing, useTheme } from '@/theme';
import type { Recording } from '@/utils/recording';
import { VOICE_MAX_SECONDS } from '@/utils/wav';

import { AppText, Icon, PressableScale } from './ui';

const HOLD_MS = 500;
const MIN_CLIP_S = 0.6;
const BARS = 24;

export function VoiceButton({
  onClip,
  disabled,
}: {
  onClip: (recording: Recording) => void;
  disabled?: boolean;
}) {
  const { t } = useTranslation();
  const { colors } = useTheme();
  const recorder = useRecorder();
  const [problem, setProblem] = useState<'tooShort' | 'failed' | null>(null);
  const [wave, setWave] = useState(() => ({ level: 0, bars: Array<number>(BARS).fill(0) }));
  const starting = useRef<Promise<boolean> | null>(null);
  const pressedAt = useRef(0);
  const ignoreRelease = useRef(false);

  const { start, stop, isRecording, level } = recorder;

  // Each new loudness value scrolls the waveform (state adjusted while rendering, no effect needed).
  if (wave.level !== level) {
    setWave({ level, bars: isRecording ? [...wave.bars.slice(1), level] : Array<number>(BARS).fill(0) });
  }

  const finish = useCallback(async () => {
    const started = starting.current;
    if (!started) return;
    starting.current = null;
    if (!(await started)) return;
    try {
      const clip = await stop();
      if (!clip || clip.durationS < MIN_CLIP_S) setProblem('tooShort');
      else onClip(clip);
    } catch {
      setProblem('failed');
    }
  }, [onClip, stop]);

  useEffect(() => {
    if (!isRecording) return undefined;
    const timer = setTimeout(() => void finish(), VOICE_MAX_SECONDS * 1000);
    return () => clearTimeout(timer);
  }, [isRecording, finish]);

  const pressIn = () => {
    if (starting.current) {
      // The second tap of tap-to-start, tap-to-stop.
      ignoreRelease.current = true;
      void finish();
      return;
    }
    ignoreRelease.current = false;
    pressedAt.current = Date.now();
    setProblem(null);
    starting.current = start().then(
      () => true,
      () => {
        starting.current = null;
        setProblem('failed');
        return false;
      },
    );
  };

  const pressOut = () => {
    if (!ignoreRelease.current && Date.now() - pressedAt.current >= HOLD_MS) void finish();
  };

  return (
    <View style={{ alignItems: 'center', gap: spacing.md }}>
      <View
        style={{ flexDirection: 'row', alignItems: 'center', height: size.waveHeight, gap: spacing.xxs }}
        accessibilityElementsHidden
        importantForAccessibility="no-hide-descendants"
      >
        {wave.bars.map((value, index) => (
          <View
            key={index}
            style={{
              width: size.waveBar,
              borderRadius: radius.bar,
              height: size.waveBar + value * (size.waveHeight - size.waveBar),
              backgroundColor: colors.primary,
            }}
          />
        ))}
      </View>
      <PressableScale
        testID="voice-button"
        onPressIn={pressIn}
        onPressOut={pressOut}
        disabled={disabled}
        accessibilityRole="button"
        accessibilityLabel={isRecording ? t('voice.recording') : t('voice.hold')}
        accessibilityHint={t('voice.holdHint')}
        accessibilityState={{ disabled: Boolean(disabled), selected: isRecording }}
        style={{
          width: size.mic,
          height: size.mic,
          // The one round control: a microphone to hold.
          borderRadius: size.mic / 2,
          alignItems: 'center',
          justifyContent: 'center',
          backgroundColor: disabled ? colors.sunken : isRecording ? colors.danger : colors.accent,
        }}
      >
        <Icon
          name={isRecording ? 'stop' : 'microphone'}
          size={size.iconXl}
          color={disabled ? colors.textMuted : isRecording ? colors.onDanger : colors.onAccent}
        />
      </PressableScale>
      <AppText weight="semibold" center accessibilityLiveRegion="polite">
        {isRecording ? t('voice.recording') : t('voice.hold')}
      </AppText>
      <AppText variant="small" muted center>
        {problem ? t(`voice.${problem}`) : t('voice.holdHint')}
      </AppText>
    </View>
  );
}
