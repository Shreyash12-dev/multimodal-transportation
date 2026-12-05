// The phone's position when permission is already granted. Never asks by itself (see PermissionDialog).
import { useQuery } from '@tanstack/react-query';

import { WEB_DEMO } from '@/api/config';
import { currentPoint } from '@/utils/location';

export function useMyLocation() {
  const query = useQuery({
    queryKey: ['location'],
    queryFn: currentPoint,
    staleTime: 60_000,
    networkMode: 'always',
    retry: false,
    // The web demo's trips start where its samples do, wherever the visitor is.
    enabled: !WEB_DEMO,
  });
  return { point: query.data ?? null, checking: query.isLoading };
}
