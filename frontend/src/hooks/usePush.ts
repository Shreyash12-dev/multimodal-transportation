// Push registration for the signed-in user, and what happens when a notification arrives or is tapped.
import { useQueryClient } from '@tanstack/react-query';
import { router } from 'expo-router';
import { useEffect } from 'react';
import { create } from 'zustand';

import { useSession } from '@/store/session';
import { listenForPushes, registerPush, type PushResult } from '@/utils/push';

import { usePermission } from './usePermission';

const useStatus = create<{ result: PushResult | null }>()(() => ({ result: null }));

/** What the last registration came to; null while it is under way. */
export const usePushStatus = () => useStatus((s) => s.result);

/**
 * Once, in the signed-in part of the app. Registers the device token whenever the permission is there (it
 * never asks by itself: see PushNotice), opens the trip a tapped notification is about, and re-reads the
 * alerts when one arrives with the app open.
 */
export function usePushRegistration(): void {
  const userId = useSession((s) => s.session?.userId);
  const { state } = usePermission('notifications');
  const client = useQueryClient();

  useEffect(() => {
    if (!userId || state === undefined) return;
    let current = true;
    useStatus.setState({ result: null });
    void registerPush().then((result) => {
      if (current) useStatus.setState({ result });
    });
    return () => {
      current = false;
    };
  }, [userId, state]);

  useEffect(
    () =>
      listenForPushes({
        onOpen: (id) => router.push(`/trip/${id}`, { withAnchor: true }),
        onReceive: (id) => void client.invalidateQueries({ queryKey: ['alerts', id] }),
      }),
    [client],
  );
}
