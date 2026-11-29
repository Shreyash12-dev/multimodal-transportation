// A browser has no secure store. The web build is for development and demos: tokens go to localStorage,
// falling back to memory when storage is blocked.
const memory = new Map<string, string>();

export const secure = {
  get: async (key: string): Promise<string | null> => {
    try {
      return window.localStorage.getItem(key);
    } catch {
      return memory.get(key) ?? null;
    }
  },
  set: async (key: string, value: string): Promise<void> => {
    memory.set(key, value);
    try {
      window.localStorage.setItem(key, value);
    } catch {
      // storage blocked: the session lasts until reload
    }
  },
  remove: async (key: string): Promise<void> => {
    memory.delete(key);
    try {
      window.localStorage.removeItem(key);
    } catch {
      // nothing stored
    }
  },
};
