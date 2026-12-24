import { describe, expect, it } from 'vitest';
import { apiParams, readFilters, toParams, withFilter } from './query';

const read = (query: string) => readFilters(new URLSearchParams(query));

describe('library filters', () => {
  it('keeps only the known filters and drops empty ones', () => {
    expect(read('q=tax&scope=mine&tag=&evil=1&year=2025')).toEqual({
      q: 'tax',
      scope: 'mine',
      year: '2025'
    });
  });

  it('writes a year as a date range for the API', () => {
    expect(apiParams(read('year=2025&kind=pdf')).toString()).toBe(
      'kind=pdf&from=2025-01-01&to=2025-12-31'
    );
  });

  it('ignores a year that is not four digits', () => {
    expect(apiParams(read('year=25')).toString()).toBe('');
  });

  it('switches a chip on and, on a second press, off', () => {
    const on = withFilter(read('q=x'), 'tag', 'car');
    expect(toParams(on).toString()).toBe('q=x&tag=car');
    expect(toParams(withFilter(on, 'tag', 'car')).toString()).toBe('q=x');
  });
});
