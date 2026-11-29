// The Voice tab when the backend says voice is off (config.voice_enabled false: the language service is not
// answering). Chat and Form still work.
import { useTranslation } from 'react-i18next';

import { EmptyOrErrorState } from './EmptyOrErrorState';

export function VoiceUnavailable({
  checking,
  onUse,
  onCheck,
}: {
  checking: boolean;
  onUse: (tab: 'text' | 'form') => void;
  onCheck: () => void;
}) {
  const { t } = useTranslation();
  return (
    <EmptyOrErrorState
      testID="voice-unavailable"
      icon="microphone-off"
      title={t('voice.offTitle')}
      message={t('voice.offBody')}
      actions={[
        { label: t('voice.useChat'), onPress: () => onUse('text'), testID: 'voice-use-chat' },
        { label: t('voice.useForm'), onPress: () => onUse('form'), variant: 'secondary', testID: 'voice-use-form' },
        { label: t('voice.checkAgain'), onPress: onCheck, variant: 'ghost', disabled: checking, testID: 'voice-check' },
      ]}
    />
  );
}
