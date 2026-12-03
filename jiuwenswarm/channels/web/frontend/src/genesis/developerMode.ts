import { useSyncExternalStore } from 'react';

/**
 * Developer mode preference (Genesis downstream isolated layer).
 *
 * - Default is OFF (`false`) to keep the left navigation bar clean for regular users.
 * - Stored locally in `localStorage` so it takes effect immediately without backend mutations.
 * - Syncs across browser tabs via the `storage` event.
 */
export const DEVELOPER_MODE_STORAGE_KEY = 'genesis.developerMode.v1';

export interface DeveloperModeStorageLike {
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
  removeItem?(key: string): void;
}

function browserLocalStorage(): DeveloperModeStorageLike | null {
  try {
    return typeof window === 'undefined' || !window.localStorage ? null : window.localStorage;
  } catch {
    return null;
  }
}

/** Read developer mode flag from storage; defaults to `false` when absent or invalid. */
export function readDeveloperMode(storage: DeveloperModeStorageLike | null): boolean {
  if (!storage) return false;
  try {
    const raw = storage.getItem(DEVELOPER_MODE_STORAGE_KEY);
    if (!raw) return false;
    const normalized = raw.trim().toLowerCase();
    return normalized === 'true' || normalized === '1';
  } catch {
    return false;
  }
}

/** Persist developer mode flag to storage; degrades silently if storage is unavailable. */
export function writeDeveloperMode(storage: DeveloperModeStorageLike | null, enabled: boolean): void {
  if (!storage) return;
  try {
    storage.setItem(DEVELOPER_MODE_STORAGE_KEY, enabled ? 'true' : 'false');
  } catch {
    // Storage unavailable: preference stays active for the current session only.
  }
}

let initialized = false;
let storageListenerBound = false;
let developerModeEnabled = false;
const listeners = new Set<() => void>();

function notifyListeners(): void {
  listeners.forEach((listener) => listener());
}

function ensureInitialized(): void {
  if (!initialized) {
    developerModeEnabled = readDeveloperMode(browserLocalStorage());
    initialized = true;
  }
  if (!storageListenerBound && typeof window !== 'undefined' && typeof window.addEventListener === 'function') {
    storageListenerBound = true;
    window.addEventListener('storage', (event: StorageEvent) => {
      if (event.key !== null && event.key !== DEVELOPER_MODE_STORAGE_KEY) return;
      const next = readDeveloperMode(browserLocalStorage());
      if (next !== developerModeEnabled) {
        developerModeEnabled = next;
        notifyListeners();
      }
    });
  }
}

export function isDeveloperModeEnabled(): boolean {
  ensureInitialized();
  return developerModeEnabled;
}

export function setDeveloperModeEnabled(enabled: boolean): void {
  const next = Boolean(enabled);
  ensureInitialized();
  writeDeveloperMode(browserLocalStorage(), next);
  if (developerModeEnabled === next) return;
  developerModeEnabled = next;
  notifyListeners();
}

export function syncDeveloperModeFromStorage(storage: DeveloperModeStorageLike | null = browserLocalStorage()): boolean {
  const next = readDeveloperMode(storage);
  initialized = true;
  if (developerModeEnabled !== next) {
    developerModeEnabled = next;
    notifyListeners();
  }
  return developerModeEnabled;
}

export function subscribeDeveloperMode(listener: () => void): () => void {
  ensureInitialized();
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

export function useDeveloperModeEnabled(): boolean {
  return useSyncExternalStore(subscribeDeveloperMode, isDeveloperModeEnabled, () => false);
}
