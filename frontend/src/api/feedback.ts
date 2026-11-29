// Crowd taps carry no name, phone number or user id (CLAUDE.md rule 10). The screen is S14 (Phase 14).
import type { FeedbackRequest, FeedbackResponse } from '@/types';

import { apiRequest } from './client';

export const sendFeedback = (body: FeedbackRequest) =>
  apiRequest<FeedbackResponse>('/v1/feedback', { method: 'POST', body });
