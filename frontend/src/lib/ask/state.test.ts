import { describe, expect, it } from 'vitest';
import { applyAskEvent, citeSegments, endAsk, newAsk } from './state';
import type { AskEvent } from '#lib/api/types.ts';

const apply = (...events: AskEvent[]) => events.reduce(applyAskEvent, newAsk());
const document = { id: 'd1', title: 't', kind: 'pdf' as const };
const offered = { n: 1, document, page: 2, chunk: 'c' };

describe('applyAskEvent', () => {
  it('collects the sources, the text and the citations', () => {
    const state = apply(
      { type: 'citations', citations: [offered] },
      { type: 'delta', text: 'It is ' },
      { type: 'delta', text: 'due. [1]' },
      { type: 'cite', n: 1, document: 'd1', page: 3, boxes: [[0, 0, 1, 0.1]] },
      { type: 'done' }
    );
    expect(state).toMatchObject({ phase: 'done', text: 'It is due. [1]', failure: null });
    expect(state.sources[0]).toMatchObject({ page: 3, boxes: [[0, 0, 1, 0.1]] });
  });

  it('adds the boxes of a second citation of the same source', () => {
    const cite = { type: 'cite', n: 1, document: 'd1', page: 2 } as const;
    const state = apply(
      { type: 'citations', citations: [offered] },
      { ...cite, boxes: [[0, 0, 1, 0.1]] },
      { ...cite, boxes: [[0, 0.5, 1, 0.6]] }
    );
    expect(state.sources[0]!.boxes).toHaveLength(2);
  });

  it.each(['llm_unavailable', 'ask_disabled', 'no_results'] as const)('explains %s', (code) => {
    const state = apply({ type: 'error', code });
    expect(state.phase).toBe('failed');
    expect(state.failure).toBeTruthy();
  });

  it('says when the answer was cut off, and keeps a finished one', () => {
    expect(endAsk(apply({ type: 'delta', text: 'a' })).phase).toBe('failed');
    expect(endAsk(apply({ type: 'done' })).phase).toBe('done');
  });
});

describe('offered passages', () => {
  it('have no boxes until the answer cites them', () => {
    expect(apply({ type: 'citations', citations: [offered] }).sources[0]!.boxes).toEqual([]);
  });
});

describe('citeSegments', () => {
  it('turns numbers of real sources into chips and leaves the rest as text', () => {
    expect(citeSegments('a [1, 2] b [9]', 2)).toEqual([
      { text: 'a ' },
      { cite: 1 },
      { cite: 2 },
      { text: ' b [9]' }
    ]);
  });
});
