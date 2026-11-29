// GET /v1/config, once per app start (feature flags, default weights, presets, cities).
import { useQuery } from '@tanstack/react-query';

import { getConfig } from '@/api/user';

export function useConfig() {
  return useQuery({
    queryKey: ['config'],
    queryFn: getConfig,
    staleTime: Infinity,
    gcTime: Infinity,
  });
}
