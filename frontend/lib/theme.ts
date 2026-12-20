/**
 * Light / dark theme helpers for AI Asset Hub.
 *
 * Storage key and class name are the contract between the blocking first-paint
 * script in `app/layout.tsx` and the app-bar toggle. Default is Hub dark
 * (U8c): absence of a stored preference applies the `dark` class; choosing
 * light persists `light` and removes the class.
 */

export const THEME_STORAGE_KEY = 'aihub-theme';
export const THEME_DARK_CLASS = 'dark';

export type ThemeMode = 'light' | 'dark';

export function readStoredTheme(): ThemeMode {
  if (typeof window === 'undefined') return 'dark';
  try {
    const raw = window.localStorage.getItem(THEME_STORAGE_KEY);
    return raw === 'light' ? 'light' : 'dark';
  } catch {
    return 'dark';
  }
}

export function applyTheme(mode: ThemeMode, root: HTMLElement = document.documentElement): void {
  if (mode === 'dark') {
    root.classList.add(THEME_DARK_CLASS);
  } else {
    root.classList.remove(THEME_DARK_CLASS);
  }
}

export function persistTheme(mode: ThemeMode): void {
  if (typeof window === 'undefined') return;
  try {
    if (mode === 'dark') {
      window.localStorage.removeItem(THEME_STORAGE_KEY);
    } else {
      window.localStorage.setItem(THEME_STORAGE_KEY, 'light');
    }
  } catch {
    /* private mode / blocked storage — in-memory class still applies */
  }
}

export function setTheme(mode: ThemeMode): void {
  applyTheme(mode);
  persistTheme(mode);
}

export function toggleTheme(): ThemeMode {
  const next: ThemeMode = document.documentElement.classList.contains(THEME_DARK_CLASS)
    ? 'light'
    : 'dark';
  setTheme(next);
  return next;
}

/** Inline script source for `<head>` — must stay sync with THEME_STORAGE_KEY / class. */
export const THEME_BOOTSTRAP_SCRIPT = `(function(){try{var k=${JSON.stringify(THEME_STORAGE_KEY)};if(localStorage.getItem(k)!=='light'){document.documentElement.classList.add(${JSON.stringify(THEME_DARK_CLASS)});}}catch(e){document.documentElement.classList.add(${JSON.stringify(THEME_DARK_CLASS)});}})();`;
