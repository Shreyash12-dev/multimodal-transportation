// Where the backend is. In development the phone loads the app from this PC, so the same host serves the
// API on port 8001: no IP address is written anywhere, and any Wi-Fi or hotspot works.
import Constants from 'expo-constants';
import { Platform } from 'react-native';

export const API_PORT = 8001;

export interface BaseUrlInput {
  override?: string | null;
  platform: string;
  /** Constants.expoConfig.hostUri, for example "192.168.1.20:8082". */
  hostUri?: string | null;
}

export function resolveBaseUrl({ override, platform, hostUri }: BaseUrlInput): string {
  const chosen = override?.trim();
  if (chosen) return chosen.replace(/\/+$/, '');
  const local = `http://localhost:${API_PORT}`;
  if (platform === 'web' || !hostUri) return local;
  const authority = hostUri.replace(/^[a-z][a-z0-9+.-]*:\/\//i, '').split('/')[0]!;
  // "[fe80::1]:8082" keeps its brackets; "host:8082" drops the port.
  const host = authority.startsWith('[')
    ? authority.slice(0, authority.indexOf(']') + 1)
    : authority.split(':')[0];
  return host ? `http://${host}:${API_PORT}` : local;
}

interface Extra {
  apiBaseUrl?: string;
  mapStyleUrl?: string;
  sentryDsn?: string;
  useMocks?: boolean;
  webDemo?: boolean;
  grievanceContact?: string;
}

const extra = (Constants.expoConfig?.extra ?? {}) as Extra;

export const API_BASE_URL = resolveBaseUrl({
  override: extra.apiBaseUrl,
  platform: Platform.OS,
  hostUri: Constants.expoConfig?.hostUri,
});

export const USE_MOCKS = extra.useMocks === true;

/** The public web demo: recorded sample answers, a banner saying so, and no feature that needs a backend. */
export const WEB_DEMO = extra.webDemo === true;

export const MAP_TILE_URL = extra.mapStyleUrl?.trim() || 'https://tile.openstreetmap.org/{z}/{x}/{y}.png';

/** Where the consent text sends questions and complaints (DPDP). A placeholder until GRIEVANCE_CONTACT is set. */
export const GRIEVANCE_CONTACT = extra.grievanceContact?.trim() || 'contact@example.com';

/**
 * Audio links are signed against the backend's PUBLIC_BASE_URL (localhost in development), which a phone
 * cannot reach. Point /media/ links at the API host the app already uses.
 */
export function mediaUrl(url: string, base: string = API_BASE_URL): string {
  const at = url.indexOf('/media/');
  return at >= 0 ? `${base}${url.slice(at)}` : url;
}
