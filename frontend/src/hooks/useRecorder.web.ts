// Hold-to-talk in the browser: Web Audio samples -> 16 kHz mono WAV (expo-audio has no web audio stream,
// and MediaRecorder cannot write the WAV or M4A the backend accepts).
import { useCallback, useEffect, useRef, useState } from 'react';

import { downsample, encodeWav, level, VOICE_SAMPLE_RATE } from '@/utils/wav';

import type { Recorder } from './useRecorder';

interface Capture {
  context: AudioContext;
  media: MediaStream;
  node: ScriptProcessorNode;
  chunks: Float32Array[];
}

function release(capture: Capture): void {
  capture.node.disconnect();
  capture.media.getTracks().forEach((track) => track.stop());
  void capture.context.close();
}

export function useRecorder(): Recorder {
  const [isRecording, setRecording] = useState(false);
  const [loudness, setLoudness] = useState(0);
  const capture = useRef<Capture | null>(null);

  const start = useCallback(async () => {
    if (capture.current) return;
    const media = await navigator.mediaDevices.getUserMedia({ audio: true });
    const context = new AudioContext();
    const source = context.createMediaStreamSource(media);
    // ScriptProcessorNode is deprecated but works everywhere without a separate worklet file.
    const node = context.createScriptProcessor(4096, 1, 1);
    const chunks: Float32Array[] = [];
    node.onaudioprocess = (event) => {
      const samples = new Float32Array(event.inputBuffer.getChannelData(0));
      chunks.push(samples);
      setLoudness(level(samples));
    };
    source.connect(node);
    node.connect(context.destination);
    capture.current = { context, media, node, chunks };
    setRecording(true);
  }, []);

  const stop = useCallback(async () => {
    const current = capture.current;
    if (!current) return null;
    capture.current = null;
    setRecording(false);
    setLoudness(0);
    const rate = current.context.sampleRate;
    release(current);
    const total = current.chunks.reduce((n, c) => n + c.length, 0);
    if (total === 0) return null;
    const joined = new Float32Array(total);
    let offset = 0;
    for (const chunk of current.chunks) {
      joined.set(chunk, offset);
      offset += chunk.length;
    }
    const samples = downsample(joined, rate, VOICE_SAMPLE_RATE);
    const sampleRate = Math.min(rate, VOICE_SAMPLE_RATE);
    return {
      blob: new Blob([encodeWav(samples, sampleRate)], { type: 'audio/wav' }),
      durationS: samples.length / sampleRate,
    };
  }, []);

  useEffect(
    () => () => {
      if (capture.current) release(capture.current);
      capture.current = null;
    },
    [],
  );

  return { isRecording, level: loudness, start, stop };
}
