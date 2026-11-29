import type { FinalResponse, OrchestratorInput } from '@/types';

import { apiRequest } from './client';

/** Retry = call again with the same object: the backend replays a finished request_id. */
export const sendPlan = (body: OrchestratorInput) =>
  apiRequest<FinalResponse>('/v1/plan', { method: 'POST', body });
