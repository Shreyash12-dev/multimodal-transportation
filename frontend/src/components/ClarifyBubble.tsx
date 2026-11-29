// status = clarify: the backend's one question as a chat bubble (S05). The answer goes back as text with
// the same request_id.
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { View } from 'react-native';
import Animated, { FadeInDown } from 'react-native-reanimated';

import { border, motion, radius, spacing, useTheme } from '@/theme';

import { SpeakerButton } from './SpeakerButton';
import { TranscriptEcho } from './TranscriptEcho';
import { AppText, Button, Icon, Input } from './ui';

export interface ClarifyBubbleProps {
  question: string;
  onReply: (answer: string) => void;
  onUseForm: () => void;
  onStartOver: () => void;
  audioUrl?: string | null;
  transcript?: string | null;
  /** The corrected transcript, sent as a new text request. Without it the transcript is only shown. */
  onCorrect?: (text: string) => void;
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
  onCorrect,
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
    <View testID="clarify" style={{ gap: spacing.md }}>
      {transcript ? (
        <AppText variant="small" muted testID="transcript">
          {t('voice.heard', { text: transcript })}
        </AppText>
      ) : null}
      {transcript && onCorrect ? (
        <TranscriptEcho key={transcript} transcript={transcript} onSend={onCorrect} disabled={busy || disabled} />
      ) : null}
      <Animated.View
        entering={FadeInDown.duration(motion.slow)}
        accessibilityLiveRegion="polite"
        style={{
          alignSelf: 'flex-start',
          maxWidth: '94%',
          flexDirection: 'row',
          gap: spacing.md,
          backgroundColor: colors.surface,
          borderWidth: border.thin,
          borderColor: colors.primary,
          borderRadius: radius.card,
          borderBottomLeftRadius: radius.bar,
          padding: spacing.lg,
        }}
      >
        <Icon name="chat-processing-outline" color={colors.primary} />
        <View style={{ flexShrink: 1 }}>
          <AppText variant="caption" muted>
            {t('clarify.title')}
          </AppText>
          <AppText weight="medium">{question}</AppText>
        </View>
      </Animated.View>
      {audioUrl ? <SpeakerButton url={audioUrl} label={t('clarify.play')} /> : null}
      <Input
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
        icon="send-outline"
        variant="cta"
        onPress={send}
        busy={busy}
        disabled={disabled || !answer.trim()}
      />
      <Button testID="clarify-form" label={t('clarify.useForm')} variant="secondary" onPress={onUseForm} />
      <Button testID="clarify-restart" label={t('clarify.startOver')} variant="ghost" onPress={onStartOver} />
    </View>
  );
}
