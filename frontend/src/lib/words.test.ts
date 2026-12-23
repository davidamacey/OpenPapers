import { afterEach, describe, expect, it, vi } from 'vitest';
import { dayOf, periodOf } from './words';

describe('periodOf', () => {
  it.each([
    [4, 'night'],
    [5, 'morning'],
    [11, 'day'],
    [17, 'evening'],
    [21, 'night']
  ])('gives the background that starts at %i o’clock', (hour, period) => {
    expect(periodOf(new Date(2026, 0, 1, hour))).toBe(period);
  });
});

describe('dayOf', () => {
  afterEach(() => vi.unstubAllEnvs());

  it('shows the day of a date as written, west of Greenwich too', () => {
    vi.stubEnv('TZ', 'America/New_York');
    expect(dayOf('2026-03-01')).toBe(
      new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' }).format(new Date(2026, 2, 1))
    );
  });

  it('is empty when there is no date', () => {
    expect(dayOf(null)).toBe('');
  });
});
