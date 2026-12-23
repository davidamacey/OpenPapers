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
