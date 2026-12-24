import { describe, expect, it } from 'vitest';
import { adapterFor } from './adapter';

describe('adapterFor', () => {
  it.each([
    ['pdf', 'original', 'pdf'],
    ['office', 'original', 'pdf'],
    ['image', 'original', 'image'],
    ['image', 'view', 'pdf'],
    ['email', 'original', 'email'],
    ['email', 'view', 'pdf'],
    ['text', 'original', 'text'],
    ['text', 'view', 'pdf']
  ] as const)('shows the %s %s with the %s adapter', (kind, variant, adapter) => {
    expect(adapterFor(kind, variant, true)).toBe(adapter);
  });

  it('shows nothing for a PDF view that was not made yet', () => {
    expect(adapterFor('office', 'original', false)).toBe('none');
    expect(adapterFor('image', 'view', false)).toBe('none');
    expect(adapterFor('other', 'original', false)).toBe('none');
  });

  it('never shows pages for a format that has none, processed or not', () => {
    expect(adapterFor('other', 'original', true)).toBe('none');
    expect(adapterFor('other', 'view', true)).toBe('none');
  });

  it('shows the original of a spreadsheet as its grid, once it is processed', () => {
    expect(adapterFor('office', 'original', true, true)).toBe('sheet');
    expect(adapterFor('office', 'view', true, true)).toBe('pdf');
    expect(adapterFor('office', 'original', false, true)).toBe('none');
  });

  it('keeps the original of an image while the view PDF is being made', () => {
    expect(adapterFor('image', 'original', false)).toBe('image');
  });
});
