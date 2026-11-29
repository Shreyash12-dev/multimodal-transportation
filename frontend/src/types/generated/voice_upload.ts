/* Generated from contracts/agents/voice_upload.json by `npm run types`. Do not edit. */

export interface VoiceUploadResponse {
  audio_url: string;
  expires_at: string;
  duration_s: number;
  content_type: 'audio/wav' | 'audio/mp4';
}
