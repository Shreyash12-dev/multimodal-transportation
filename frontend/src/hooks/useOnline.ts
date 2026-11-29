// Is there a network connection? Drives the offline banner and disables Send (Frontend Guide §8).
import NetInfo from '@react-native-community/netinfo';
import { focusManager, onlineManager } from '@tanstack/react-query';
import { useSyncExternalStore } from 'react';
import { AppState, Platform } from 'react-native';

/** Call once at start. Only "not connected" counts: a hotspot without internet still reaches the PC. */
export function watchNetwork(): void {
  onlineManager.setEventListener((setOnline) =>
    NetInfo.addEventListener((state) => setOnline(state.isConnected !== false)),
  );
}

/**
 * Call once at start. On a phone nothing tells the query client that the app went to the background, so
 * polling would go on there; a browser already reports it.
 */
export function watchAppFocus(): void {
  if (Platform.OS === 'web') return;
  focusManager.setEventListener((setFocused) => {
    const sub = AppState.addEventListener('change', (state) => setFocused(state === 'active'));
    return () => sub.remove();
  });
}

export function useOnline(): boolean {
  return useSyncExternalStore(
    (changed) => onlineManager.subscribe(changed),
    () => onlineManager.isOnline(),
    () => true,
  );
}
