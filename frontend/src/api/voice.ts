// POST /v1/voice/upload (multipart field "file"); the returned audio_url goes into /v1/plan.
import type { VoiceUploadResponse } from '@/types';
import { toUploadPart, type Recording } from '@/utils/recording';

import { apiRequest } from './client';

/** A 30 s recording is about 1 MB: slower than an ordinary call on a weak network. */
export const UPLOAD_TIMEOUT_MS = 15_000;

export async function uploadVoice(recording: Recording): Promise<VoiceUploadResponse> {
  const form = new FormData();
  toUploadPart(form, recording);
  return apiRequest<VoiceUploadResponse>('/v1/voice/upload', {
    method: 'POST',
    form,
    timeoutMs: UPLOAD_TIMEOUT_MS,
  });
}
