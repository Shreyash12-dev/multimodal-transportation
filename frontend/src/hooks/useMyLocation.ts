// The phone's position when permission is already granted. Never asks by itself (see PermissionDialog).
import { useQuery } from '@tanstack/react-query';

import { currentPoint } from '@/utils/location';

export function useMyLocation() {
  const query = useQuery({
    queryKey: ['location'],
    queryFn: currentPoint,
    staleTime: 60_000,
    networkMode: 'always',
    retry: false,
  });
  return { point: query.data ?? null, checking: query.isLoading };
}
