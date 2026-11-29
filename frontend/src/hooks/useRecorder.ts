// Hold-to-talk recording on a phone: expo-audio's PCM stream written to a 16 kHz mono WAV.
import {
  setAudioModeAsync,
  useAudioStream,
  type AudioStreamBuffer,
} from 'expo-audio';
import { useCallback, useEffect, useRef, useState } from 'react';

import type { Recording } from '@/utils/recording';
import { level, VOICE_SAMPLE_RATE } from '@/utils/wav';

export interface Recorder {
  isRecording: boolean;
  /** Loudness 0..1 of the latest audio. */
  level: number;
  start: () => Promise<void>;
  /** The finished clip, or null when nothing was recorded. */
  stop: () => Promise<Recording | null>;
}

export function useRecorder(): Recorder {
  const [isRecording, setRecording] = useState(false);
  const [loudness, setLoudness] = useState(0);
  const active = useRef(false);

  const onBuffer = useCallback((buffer: AudioStreamBuffer) => {
    if (active.current) setLoudness(level(new Int16Array(buffer.data), 0x8000));
  }, []);

  const { stream } = useAudioStream({
    sampleRate: VOICE_SAMPLE_RATE,
    channels: 1,
    encoding: 'int16',
    onBuffer,
  });

  const start = useCallback(async () => {
    await setAudioModeAsync({ allowsRecording: true, playsInSilentMode: true });
    await stream.start();
    await stream.startFileRecordingAsync({ format: 'wav' });
    active.current = true;
    setRecording(true);
  }, [stream]);

  const stop = useCallback(async () => {
    if (!active.current) return null;
    active.current = false;
    setRecording(false);
    setLoudness(0);
    try {
      const file = await stream.stopFileRecordingAsync();
      return { uri: file.uri, durationS: file.duration };
    } finally {
      stream.stop();
      await setAudioModeAsync({ allowsRecording: false }).catch(() => undefined);
    }
  }, [stream]);

  // Leaving the screen while recording releases the microphone.
  useEffect(
    () => () => {
      if (active.current) {
        active.current = false;
        stream.stop();
      }
    },
    [stream],
  );

  return { isRecording, level: loudness, start, stop };
}
