// Keep the app usable when browser storage is disabled or its quota is full.
export function createBrowserStorage(getStorage = () => globalThis.localStorage) {
  const fallback = new Map();
  return {
    getItem(key) {
      if (fallback.has(key)) return fallback.get(key);
      try { return getStorage()?.getItem(key) ?? null; }
      catch { return null; }
    },
    setItem(key, value) {
      const text = String(value);
      try {
        const storage = getStorage();
        if (!storage) throw new Error('Storage unavailable');
        storage.setItem(key, text);
        fallback.delete(key);
        return true;
      } catch {
        fallback.set(key, text);
        return false;
      }
    },
    removeItem(key) {
      try { getStorage()?.removeItem(key); }
      catch { /* Keep a session-local tombstone when removal is blocked. */ }
      finally { fallback.set(key, null); }
    },
  };
}

export const browserStorage = createBrowserStorage();
