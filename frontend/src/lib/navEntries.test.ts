import { describe, expect, it } from 'vitest';
import { currentEntry } from './navEntries';

describe('currentEntry', () => {
  it('marks a section for its pages, and the library for a document', () => {
    expect(currentEntry('/')).toBe('/');
    expect(currentEntry('/d/abc')).toBe('/');
    expect(currentEntry('/settings/sources')).toBe('/settings');
    expect(currentEntry('/search')).toBe('/search');
    expect(currentEntry('/searching')).toBe('');
    expect(currentEntry('/signin')).toBe('');
  });
});
