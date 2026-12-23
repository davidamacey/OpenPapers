import { describe, expect, it } from 'vitest';
import { periodOf } from './words';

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
