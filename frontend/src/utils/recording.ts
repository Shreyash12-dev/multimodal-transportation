// A finished recording on a phone: a WAV file in the app cache.
import { File } from 'expo-file-system';

export interface Recording {
  durationS: number;
  /** Native: file URI of the WAV. */
  uri?: string;
  /** Web: the WAV itself. */
  blob?: Blob;
}

/** Delete the WAV from the app cache once it has been uploaded. */
export function discardRecording(recording: Recording): void {
  if (!recording.uri) return;
  try {
    new File(recording.uri).delete();
  } catch {
    // already gone: nothing to remove
  }
}

export function toUploadPart(form: FormData, recording: Recording): void {
  if (!recording.uri) throw new Error('No audio file');
  // Expo's fetch reads a File's bytes, name and type; it does not accept React Native's {uri} objects.
  form.append('file', new File(recording.uri) as unknown as Blob);
}
