// An ApiError (or anything thrown) -> the sentence the user reads (Frontend Guide §8).
import type { TFunction } from 'i18next';

import { API_BASE_URL } from '@/api/config';
import { isApiError } from '@/api/errors';
import type { Language } from '@/types';
import { localDigits } from '@/utils/format';

export function errorText(error: unknown, t: TFunction, lang: Language): string {
  if (!isApiError(error)) return t('errors.generic');
  switch (error.kind) {
    case 'offline':
      return t('errors.offline');
    case 'unreachable':
      return __DEV__ ? t('errors.unreachableAt', { url: API_BASE_URL }) : t('errors.unreachable');
    case 'timeout':
      return t('errors.timeout');
    case 'server':
      return t('errors.server');
    case 'rate_limited':
      return error.retryAfterS
        ? t('errors.rateLimitedFor', { seconds: localDigits(String(error.retryAfterS), lang) })
        : t('errors.rateLimited');
    case 'outside_area':
      return t('errors.outsideArea');
    default:
      return error.code === 'clock_skew' ? t('errors.clockSkew') : t('errors.generic');
  }
}
