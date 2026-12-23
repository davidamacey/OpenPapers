// Provenance: cases adapted from OpenSuite's frontend/src/lib/portal/marks.test.ts (commit 4752f1a).
import { describe, expect, it } from 'vitest';
import { markedSegments } from './marks';

describe('markedSegments', () => {
  it('cuts a snippet at its marks, counting code points', () => {
    expect(markedSegments('😀 gas bill', [[2, 5]])).toEqual([
      { text: '😀 ', marked: false },
      { text: 'gas', marked: true },
      { text: ' bill', marked: false }
    ]);
  });

  it('joins overlapping marks and drops empty or outside ones', () => {
    expect(
      markedSegments('abcdef', [
        [3, 3],
        [1, 4],
        [0, 2],
        [9, 12]
      ])
    ).toEqual([
      { text: 'abcd', marked: true },
      { text: 'ef', marked: false }
    ]);
  });
});
