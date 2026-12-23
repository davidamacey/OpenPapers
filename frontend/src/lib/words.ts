// Provenance: periodOf copied from OpenSuite's frontend/src/lib/words.ts (commit 4752f1a).

/** The part of the visitor's day; each has its own background. */
export type Period = 'morning' | 'day' | 'evening' | 'night';

export function periodOf(now: Date): Period {
  const hour = now.getHours();
  if (hour >= 5 && hour < 11) return 'morning';
  if (hour >= 11 && hour < 17) return 'day';
  if (hour >= 17 && hour < 21) return 'evening';
  return 'night';
}

/** A stored date or time as the visitor writes dates. */
export function dayOf(value: string | null): string {
  if (!value) return '';
  // A date with no time is read as midnight UTC: shown in UTC it stays the day that was written.
  const timeZone = value.includes('T') ? undefined : 'UTC';
  return new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeZone }).format(
    new Date(value)
  );
}

export function sizeOf(bytes: number): string {
  const [unit, value] =
    bytes < 1_000_000
      ? (['kilobyte', bytes / 1000] as const)
      : (['megabyte', bytes / 1e6] as const);
  return new Intl.NumberFormat(undefined, {
    style: 'unit',
    unit,
    maximumFractionDigits: 1
  }).format(value);
}
