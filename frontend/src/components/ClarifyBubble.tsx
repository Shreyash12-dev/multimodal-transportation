// status = clarify: the backend's one question as a chat bubble (S05). The answer goes back as text with
// the same request_id.
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { View } from 'react-native';

import { radius, spacing, useTheme } from '@/theme';

import { SpeakerButton } from './SpeakerButton';
import { AppText, Button, Field, Icon } from './ui';

export interface ClarifyBubbleProps {
  question: string;
  onReply: (answer: string) => void;
  onUseForm: () => void;
  onStartOver: () => void;
  audioUrl?: string | null;
  transcript?: string | null;
  busy?: boolean;
  disabled?: boolean;
}

export function ClarifyBubble({
  question,
  onReply,
  onUseForm,
  onStartOver,
  audioUrl,
  transcript,
  busy,
  disabled,
}: ClarifyBubbleProps) {
  const { t } = useTranslation();
  const { colors } = useTheme();
  const [answer, setAnswer] = useState('');
  const send = () => {
    const text = answer.trim();
    if (!text || busy || disabled) return;
    onReply(text);
    setAnswer('');
  };
  return (
    <View testID="clarify" style={{ gap: spacing.sm }}>
      {transcript ? (
        <AppText variant="small" muted testID="transcript">
          {t('voice.heard', { text: transcript })}
        </AppText>
      ) : null}
      <View
        accessibilityLiveRegion="polite"
        style={{
          alignSelf: 'flex-start',
          maxWidth: '92%',
          flexDirection: 'row',
          gap: spacing.sm,
          backgroundColor: colors.surface,
          borderWidth: 1,
          borderColor: colors.border,
          borderRadius: radius.lg,
          borderBottomLeftRadius: 4,
          padding: spacing.md,
        }}
      >
        <Icon name="chatbubble-ellipses" color={colors.primary} />
        <View style={{ flexShrink: 1 }}>
          <AppText variant="small" muted>
            {t('clarify.title')}
          </AppText>
          <AppText weight="semibold">{question}</AppText>
        </View>
      </View>
      {audioUrl ? <SpeakerButton url={audioUrl} label={t('clarify.play')} /> : null}
      <Field
        testID="clarify-answer"
        label={t('clarify.placeholder')}
        value={answer}
        onChangeText={setAnswer}
        onSubmitEditing={send}
        returnKeyType="send"
      />
      <Button
        testID="clarify-reply"
        label={t('clarify.reply')}
        icon="send"
        onPress={send}
        busy={busy}
        disabled={disabled || !answer.trim()}
      />
      <Button testID="clarify-form" label={t('clarify.useForm')} variant="secondary" onPress={onUseForm} />
      <Button testID="clarify-restart" label={t('clarify.startOver')} variant="text" onPress={onStartOver} />
    </View>
  );
}
