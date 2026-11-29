// What the speech recogniser heard, as text the user can correct and send (Frontend Guide §9).
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { View } from 'react-native';

import { spacing } from '@/theme';

import { Button, Input } from './ui';

export function TranscriptEcho({
  transcript,
  onSend,
  disabled,
}: {
  transcript: string;
  onSend: (text: string) => void;
  disabled?: boolean;
}) {
  const { t } = useTranslation();
  const [text, setText] = useState(transcript);
  const corrected = text.trim();
  return (
    <View testID="transcript-echo" style={{ gap: spacing.sm }}>
      <Input testID="transcript-input" label={t('voice.edit')} value={text} onChangeText={setText} multiline />
      <Button
        testID="transcript-send"
        label={t('voice.sendCorrected')}
        icon="send-outline"
        variant="secondary"
        // Sending the same words again would get the same answer.
        disabled={disabled || !corrected || corrected === transcript.trim()}
        onPress={() => onSend(corrected)}
      />
    </View>
  );
}
