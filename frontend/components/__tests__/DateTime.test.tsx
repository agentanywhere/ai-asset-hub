import fs from 'node:fs';
import path from 'node:path';
import { render } from '@testing-library/react';
import { DateTime, formatDateTime } from '../DateTime';

const FRONTEND_ROOT = path.join(__dirname, '..', '..');

function sourceFiles(dir: string): string[] {
  return fs.readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) return entry.name === '__tests__' ? [] : sourceFiles(full);
    return /\.tsx?$/.test(entry.name) ? [full] : [];
  });
}

describe('DateTime', () => {
  it('formats in UTC whatever offset the API sent', () => {
    expect(formatDateTime('2026-01-02T03:04:05.678901Z')).toBe('2026-01-02 03:04:05 UTC');
    expect(formatDateTime('2026-01-02T03:04:05+05:30')).toBe('2026-01-01 21:34:05 UTC');
  });

  it('reads a timestamp without an offset as UTC, not as local time', () => {
    expect(formatDateTime('2026-01-02T03:04:05')).toBe('2026-01-02 03:04:05 UTC');
  });

  it('can show the date alone', () => {
    expect(formatDateTime('2026-01-02T03:04:05Z', true)).toBe('2026-01-02');
  });

  it.each([null, undefined, '', 'not a date'])('shows a dash for %p', (value) => {
    const { container } = render(<DateTime value={value} />);
    expect(container).toHaveTextContent('—');
    expect(container.querySelector('time')).toBeNull();
  });

  it('keeps the machine-readable value on the element', () => {
    const { container } = render(<DateTime value="2026-01-02T03:04:05Z" />);
    expect(container.querySelector('time')).toHaveAttribute('datetime', '2026-01-02T03:04:05Z');
  });

  it('is the only way pages and components format a date', () => {
    // toLocaleString() on a date differs between server and browser, which breaks
    // hydration and drops the dark theme on a direct load.
    const runtimeFormat = /new Date\([^)]*\)\s*\.toLocale|\.toLocale(Date|Time)String\(|Intl\.DateTimeFormat/;
    const offenders = ['app', 'components']
      .flatMap((dir) => sourceFiles(path.join(FRONTEND_ROOT, dir)))
      .filter((file) => runtimeFormat.test(fs.readFileSync(file, 'utf8')))
      .map((file) => path.relative(FRONTEND_ROOT, file));
    expect(offenders).toEqual([]);
  });
});
