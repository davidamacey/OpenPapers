import { describe, expect, it } from 'vitest';
import { anchorBoxes, anchorQuery, readAnchor } from './anchor';

const read = (query: string) => readAnchor(new URLSearchParams(query));

describe('readAnchor', () => {
  it('reads the page, chunk and element of a deep link', () => {
    expect(read('page=3&hl=abc&el=2')).toEqual({ page: 3, chunk: 'abc', element: 2, region: null });
  });

  it('reads a region that survives a reprocess', () => {
    expect(read('page=2&region=0.1,0.2,0.3,0.4').region).toEqual([0.1, 0.2, 0.3, 0.4]);
  });

  it.each([
    'region=0.1,0.2,0.3',
    'region=0.5,0.2,0.3,0.4',
    'region=0,0,2,1',
    'region=a,b,c,d',
    'region=,,,'
  ])('ignores the bad %s', (query) => {
    expect(read(query).region).toBeNull();
  });

  it('starts at page 1 when the page is missing or not a number', () => {
    expect(read('page=0').page).toBe(1);
    expect(read('page=x').page).toBe(1);
    expect(read('').page).toBe(1);
  });
});

describe('anchorQuery', () => {
  it('writes a query that reads back the same', () => {
    const query = anchorQuery({ page: 4, chunk: 'c9', element: 0 });
    expect(query).toBe('?page=4&hl=c9&el=0');
    expect(read(query)).toMatchObject({ page: 4, chunk: 'c9', element: 0 });
  });

  it('carries the cited region, so a box shows even without the chunk', () => {
    const query = anchorQuery({
      page: 2,
      chunk: 'c',
      boxes: [
        [0.1, 0.2, 0.5, 0.3],
        [0.2, 0.4, 0.9, 0.5]
      ]
    });
    expect(read(query).region).toEqual([0.1, 0.2, 0.9, 0.5]);
  });
});

describe('anchorBoxes', () => {
  const chunk = {
    elements: [
      { page: 2, box: [0, 0, 1, 0.1] as [number, number, number, number] },
      { page: 3, box: [0, 0.2, 1, 0.3] as [number, number, number, number] }
    ]
  };

  it('groups the boxes of a chunk by page', () => {
    expect([...anchorBoxes(read('page=2&hl=c'), chunk).keys()]).toEqual([2, 3]);
  });

  it('keeps only the named element', () => {
    expect([...anchorBoxes(read('page=3&hl=c&el=1'), chunk)]).toEqual([[3, [[0, 0.2, 1, 0.3]]]]);
  });

  it('prefers the chunk over the region', () => {
    const anchor = read('page=2&hl=c&region=0,0,1,1');
    expect(anchorBoxes(anchor, chunk).get(2)).toEqual([[0, 0, 1, 0.1]]);
  });

  it('draws a region on the linked page', () => {
    expect([...anchorBoxes(read('page=4&region=0,0,1,0.5'), null)]).toEqual([
      [4, [[0, 0, 1, 0.5]]]
    ]);
  });
});
