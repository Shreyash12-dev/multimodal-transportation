// Plays an audio_url from the backend when pressed. Never autoplays (Frontend Guide §9).
import { useAudioPlayer } from 'expo-audio';

import { mediaUrl } from '@/api/config';

import { Button } from './ui';

export function SpeakerButton({ url, label }: { url: string; label: string }) {
  const player = useAudioPlayer(mediaUrl(url));
  return (
    <Button
      label={label}
      icon="volume-high"
      variant="ghost"
      testID="speaker"
      onPress={() => {
        void player.seekTo(0);
        player.play();
      }}
    />
  );
}
