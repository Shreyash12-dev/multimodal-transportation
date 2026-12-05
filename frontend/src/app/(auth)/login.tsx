// S03: phone number, then the 6-digit code. Tokens go to the secure store; no user_id is ever sent.
import { useMutation } from '@tanstack/react-query';
import { router } from 'expo-router';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { View } from 'react-native';

import { requestOtp, verifyOtp } from '@/api/auth';
import { WEB_DEMO } from '@/api/config';
import { isApiError } from '@/api/errors';
import { errorText } from '@/components/errorText';
import { AppText, Button, Illustration, Input, OtpInput, Row, Screen, Tag } from '@/components/ui';
import { useConfig } from '@/hooks/useConfig';
import { usePrefs } from '@/store/prefs';
import { useSession } from '@/store/session';
import { clearUserData } from '@/store/signOut';
import { size, spacing } from '@/theme';

export default function Login() {
  const { t } = useTranslation();
  const language = usePrefs((s) => s.language);
  const config = useConfig();
  const [phone, setPhone] = useState('');
  const [otp, setOtp] = useState('');
  const [codeSent, setCodeSent] = useState(false);
  const [invalid, setInvalid] = useState(false);

  const send = useMutation({
    mutationFn: () => requestOtp({ phone: phone.trim() }),
    networkMode: 'always',
    onSuccess: () => {
      setCodeSent(true);
      setOtp('');
    },
  });

  const verify = useMutation({
    mutationFn: () => verifyOtp({ phone: phone.trim(), otp, language }),
    networkMode: 'always',
    onSuccess: async (tokens) => {
      const known = usePrefs.getState().setupUserId === tokens.user_id;
      if (!known) {
        // A different account on this phone: nothing of the previous one is kept.
        clearUserData();
      }
      await useSession.getState().setTokens(tokens);
      // A known account goes straight to the app (the layout's gate moves it on).
      if (!known) router.replace('/setup');
    },
  });

  const demo = send.data?.demo ?? config.data?.demo_mode ?? false;
  const phoneOk = phone.replace(/\D/g, '').length >= 10;
  const otpOk = /^\d{6}$/.test(otp);

  const verifyMessage = verify.error
    ? isApiError(verify.error) && verify.error.kind === 'unauthorized'
      ? t('login.wrongCode')
      : errorText(verify.error, t, language)
    : null;

  const submitPhone = () => {
    if (!phoneOk) return setInvalid(true);
    send.mutate();
  };
  const submitOtp = () => {
    if (!otpOk) return setInvalid(true);
    verify.mutate();
  };

  const footer = codeSent ? (
    <>
      <Button
        label={t('login.verify')}
        variant="cta"
        onPress={submitOtp}
        busy={verify.isPending}
        testID="login-verify"
      />
      <Button
        label={t('login.changeNumber')}
        variant="ghost"
        testID="login-change"
        onPress={() => {
          setCodeSent(false);
          setInvalid(false);
          verify.reset();
          send.reset();
        }}
      />
    </>
  ) : (
    <Button label={t('login.sendCode')} variant="cta" onPress={submitPhone} busy={send.isPending} testID="login-send" />
  );

  return (
    <Screen testID="login" edges={['top', 'bottom', 'left', 'right']} footer={footer}>
      <View style={{ flex: 1, justifyContent: 'center', gap: spacing.xl }}>
        <View style={{ alignItems: 'center', gap: spacing.sm }}>
          <Illustration name="trips" width={size.illustrationSm} />
          <AppText variant="title" center>
            {t('login.title')}
          </AppText>
          <AppText muted center>
            {codeSent ? t('login.otpSent', { phone: phone.trim() }) : t('login.subtitle')}
          </AppText>
          {demo ? (
            <Row style={{ justifyContent: 'center' }}>
              <Tag label={t('login.demo')} icon="cellphone-message" />
            </Row>
          ) : null}
          {WEB_DEMO ? (
            <AppText weight="medium" center testID="demo-login-hint">
              {t('demo.login')}
            </AppText>
          ) : null}
        </View>
        {codeSent ? (
          <OtpInput
            testID="login-otp"
            label={t('login.otp')}
            value={otp}
            onChangeText={(text) => {
              setOtp(text.replace(/\D/g, '').slice(0, 6));
              setInvalid(false);
              verify.reset();
            }}
            error={invalid && !otpOk ? t('login.invalidOtp') : verifyMessage}
            onSubmitEditing={submitOtp}
          />
        ) : (
          <Input
            testID="login-phone"
            icon="phone-outline"
            label={t('login.phone')}
            placeholder={t('login.phonePlaceholder')}
            value={phone}
            onChangeText={(text) => {
              setPhone(text.replace(/[^\d+ ]/g, '').slice(0, 16));
              setInvalid(false);
              send.reset();
            }}
            keyboardType="phone-pad"
            autoComplete="tel"
            textContentType="telephoneNumber"
            error={
              invalid && !phoneOk
                ? t('login.invalidPhone')
                : send.error
                  ? errorText(send.error, t, language)
                  : null
            }
            onSubmitEditing={submitPhone}
          />
        )}
      </View>
    </Screen>
  );
}
