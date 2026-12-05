// The Voice tab when the backend says voice is off (config.voice_enabled false: the language service is not
// answering). Chat and Form still work.
import { useTranslation } from 'react-i18next';

import { WEB_DEMO } from '@/api/config';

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
      title={t(WEB_DEMO ? 'demo.fullVersion' : 'voice.offTitle')}
      message={t(WEB_DEMO ? 'demo.voice' : 'voice.offBody')}
      actions={[
        { label: t('voice.useChat'), onPress: () => onUse('text'), testID: 'voice-use-chat' },
        { label: t('voice.useForm'), onPress: () => onUse('form'), variant: 'secondary', testID: 'voice-use-form' },
        ...(WEB_DEMO
          ? []
          : [
              {
                label: t('voice.checkAgain'),
                onPress: onCheck,
                variant: 'ghost' as const,
                disabled: checking,
                testID: 'voice-check',
              },
            ]),
      ]}
    />
  );
}
