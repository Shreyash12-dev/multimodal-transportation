// A finished recording in the browser: WAV bytes in memory.
export interface Recording {
  durationS: number;
  uri?: string;
  blob?: Blob;
}

/** In the browser the recording is only in memory. */
export function discardRecording(_recording: Recording): void {}

export function toUploadPart(form: FormData, recording: Recording): void {
  if (!recording.blob) throw new Error('No audio data');
  form.append('file', recording.blob, 'voice.wav');
}
