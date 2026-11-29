// Current state of a permission, re-read when the app comes back from the phone's settings.
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useCallback, useEffect } from 'react';
import { AppState, Linking, Platform } from 'react-native';

import { getPermission, requestPermission, type PermissionKind } from '@/utils/permissions';

export function usePermission(kind: PermissionKind) {
  const client = useQueryClient();
  const query = useQuery({
    queryKey: ['permission', kind],
    queryFn: () => getPermission(kind),
    staleTime: 0,
    networkMode: 'always',
  });

  useEffect(() => {
    const sub = AppState.addEventListener('change', (state) => {
      if (state === 'active') void client.invalidateQueries({ queryKey: ['permission', kind] });
    });
    return () => sub.remove();
  }, [client, kind]);

  const request = useCallback(async () => {
    const state = await requestPermission(kind);
    client.setQueryData(['permission', kind], state);
    if (kind === 'location' && state === 'granted') {
      void client.invalidateQueries({ queryKey: ['location'] });
    }
    return state;
  }, [client, kind]);

  /** A browser keeps its permissions in the address bar; only phones have a settings page to open. */
  const openSettings = Platform.OS === 'web' ? undefined : () => void Linking.openSettings();

  return { state: query.data, request, openSettings };
}
