'use client';

import { useEffect, useState } from 'react';
import { Moon, Sun } from 'lucide-react';
import { readStoredTheme, setTheme, type ThemeMode } from '@/lib/theme';

/**
 * App-bar theme control. Default is Hub dark (no stored preference).
 * Choice is persisted via `aihub-theme`; the layout bootstrap script applies
 * it before first paint.
 */
export function ThemeToggle() {
  const [mode, setMode] = useState<ThemeMode>('dark');

  useEffect(() => {
    setMode(readStoredTheme());
  }, []);

  function onToggle() {
    const next: ThemeMode = mode === 'dark' ? 'light' : 'dark';
    setTheme(next);
    setMode(next);
  }

  const label = mode === 'dark' ? 'Switch to light theme' : 'Switch to dark theme';

  return (
    <button
      type="button"
      className="btn btn-ghost btn-sm theme-toggle"
      data-testid="theme-toggle"
      aria-label={label}
      title={label}
      onClick={onToggle}
    >
      {mode === 'dark' ? <Sun aria-hidden size={16} /> : <Moon aria-hidden size={16} />}
      <span className="theme-toggle-label">{mode === 'dark' ? 'Light' : 'Dark'}</span>
    </button>
  );
}
