// S03: phone number, then the 6-digit code. Tokens go to the secure store; no user_id is ever sent.
import { useMutation } from '@tanstack/react-query';
import { router } from 'expo-router';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { requestOtp, verifyOtp } from '@/api/auth';
import { isApiError } from '@/api/errors';
import { errorText } from '@/components/errorText';
import { AppText, Button, Field, Screen } from '@/components/ui';
import { EstimateTag } from '@/components/EstimateTag';
import { useConfig } from '@/hooks/useConfig';
import { usePlan } from '@/store/plan';
import { usePrefs } from '@/store/prefs';
import { useSession } from '@/store/session';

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
        usePrefs.getState().resetUserDefaults();
        usePlan.getState().reset();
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

  return (
    <Screen testID="login" edges={['top', 'bottom', 'left', 'right']}>
      <AppText variant="title">{t('login.title')}</AppText>
      {demo ? <EstimateTag label={t('login.demo')} /> : null}
      {codeSent ? (
        <>
          <AppText>{t('login.otpSent', { phone: phone.trim() })}</AppText>
          <Field
            testID="login-otp"
            label={t('login.otp')}
            value={otp}
            onChangeText={(text) => {
              setOtp(text.replace(/\D/g, '').slice(0, 6));
              setInvalid(false);
              verify.reset();
            }}
            keyboardType="number-pad"
            autoComplete="one-time-code"
            textContentType="oneTimeCode"
            maxLength={6}
            error={invalid && !otpOk ? t('login.invalidOtp') : verifyMessage}
            onSubmitEditing={submitOtp}
            autoFocus
          />
          <Button label={t('login.verify')} onPress={submitOtp} busy={verify.isPending} testID="login-verify" />
          <Button
            label={t('login.changeNumber')}
            variant="text"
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
        <>
          <Field
            testID="login-phone"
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
          <Button label={t('login.sendCode')} onPress={submitPhone} busy={send.isPending} testID="login-send" />
        </>
      )}
    </Screen>
  );
}
