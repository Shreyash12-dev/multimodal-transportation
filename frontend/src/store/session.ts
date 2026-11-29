// Tokens and who is signed in. Persisted only in the secure store. The app never sends user_id.
import { create } from 'zustand';

import type { TokenResponse } from '@/types';
import { secure } from '@/utils/secure';

const KEY = 'travel.session';

export interface Session {
  accessToken: string;
  refreshToken: string;
  userId: string;
  demo: boolean;
}

interface SessionState {
  hydrated: boolean;
  session: Session | null;
  hydrate: () => Promise<void>;
  setTokens: (tokens: TokenResponse) => Promise<void>;
  clear: () => Promise<void>;
}

export const useSession = create<SessionState>()((set) => ({
  hydrated: false,
  session: null,
  hydrate: async () => {
    let session: Session | null = null;
    try {
      const raw = await secure.get(KEY);
      session = raw ? (JSON.parse(raw) as Session) : null;
    } catch {
      session = null; // unreadable: sign in again
    }
    set({ hydrated: true, session });
  },
  setTokens: async (tokens) => {
    const session: Session = {
      accessToken: tokens.access_token,
      refreshToken: tokens.refresh_token,
      userId: tokens.user_id,
      demo: tokens.demo,
    };
    set({ session });
    // The refresh token rotates: the new one must be saved or the next start would present a used one.
    await secure.set(KEY, JSON.stringify(session));
  },
  clear: async () => {
    set({ session: null });
    await secure.remove(KEY);
  },
}));
