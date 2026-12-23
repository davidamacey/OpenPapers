import { afterEach, describe, expect, it, vi } from 'vitest';
import type { Activity } from './api/types';
import { activityOf, dayOf } from './words';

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

describe('activityOf', () => {
  const entry: Activity = {
    at: '2026-03-01T10:00:00Z',
    action: 'view',
    actor: { id: 'p1', name: 'Ann' },
    via_link: false,
    refused: false,
    visibility: null
  };

  it.each<[Partial<Activity>, string]>([
    [{}, 'Ann: Viewed'],
    [{ action: 'link_open', actor: null, via_link: true }, 'Somebody with a link: Link opened'],
    [
      { action: 'link_open', actor: null, via_link: true, refused: true },
      'Somebody with a link: Wrong passphrase for a link'
    ],
    [{ action: 'share', visibility: 'family' }, 'Ann: Visibility set to Family'],
    [{ action: 'download', actor: null }, 'A former account: Downloaded']
  ])('says who did what (%o)', (change, said) => {
    expect(activityOf({ ...entry, ...change })).toBe(said);
  });
});
