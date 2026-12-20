const HAS_ZONE = /(?:z|[+-]\d{2}:?\d{2})$/i;

/**
 * Format an API timestamp as `YYYY-MM-DD HH:MM:SS UTC`.
 *
 * The text must not depend on the runtime's locale, time zone or ICU data.
 * `Date.prototype.toLocaleString()` depends on all three, so the server and the
 * browser render different text, React abandons hydration, and re-rendering the
 * document drops the `dark` class from `<html>`.
 */
export function formatDateTime(value: string | null | undefined, dateOnly = false): string {
  if (!value) return '—';
  // A timestamp without an offset is UTC; `Date` would read it as local time.
  const date = new Date(value.includes('T') && !HAS_ZONE.test(value) ? `${value}Z` : value);
  if (Number.isNaN(date.getTime())) return '—';
  const iso = date.toISOString();
  return dateOnly ? iso.slice(0, 10) : `${iso.slice(0, 10)} ${iso.slice(11, 19)} UTC`;
}

/** The one way to show a timestamp. Safe in server and client components. */
export function DateTime({ value, dateOnly }: { value: string | null | undefined; dateOnly?: boolean }) {
  const text = formatDateTime(value, dateOnly);
  return value && text !== '—' ? <time dateTime={value}>{text}</time> : <>{text}</>;
}
