import type { AskErrorCode, AskEvent, AskSource } from '#lib/api/types.ts';

const EXPLANATIONS: Record<AskErrorCode, string> = {
  llm_unavailable: 'The answering model is not available right now.',
  ask_disabled: 'Ask is switched off for your account.',
  no_results: 'Nothing you can read matches this question.',
  not_ready: 'Ask is not ready yet. Try again in a moment.'
};
const CUT_OFF = 'The answer was cut off. Try asking again.';
const FAILED = 'The answer could not be written. Try again in a moment.';

export type AskState = {
  phase: 'waiting' | 'answering' | 'done' | 'failed';
  sources: AskSource[];
  text: string;
  failure: string | null;
};

export function newAsk(): AskState {
  return { phase: 'waiting', sources: [], text: '', failure: null };
}

export function failAsk(state: AskState, failure: string = FAILED): AskState {
  return { ...state, phase: 'failed', failure };
}

/** A citation points its source at the cited page; its boxes join the earlier ones of that page. */
function cited(source: AskSource, cite: Extract<AskEvent, { type: 'cite' }>, seen: boolean) {
  const boxes = seen && source.page === cite.page ? [...source.boxes, ...cite.boxes] : cite.boxes;
  return { ...source, page: cite.page, boxes };
}

export function applyAskEvent(
  state: AskState & { seen?: number[] },
  event: AskEvent
): AskState & { seen?: number[] } {
  switch (event.type) {
    case 'citations':
      return { ...state, sources: event.citations.map((offered) => ({ ...offered, boxes: [] })) };
    case 'delta':
      return { ...state, phase: 'answering', text: state.text + event.text };
    case 'cite': {
      const seen = state.seen ?? [];
      return {
        ...state,
        seen: [...seen, event.n],
        sources: state.sources.map((source) =>
          source.n === event.n ? cited(source, event, seen.includes(event.n)) : source
        )
      };
    }
    case 'done':
      return { ...state, phase: 'done' };
    case 'error':
      return failAsk(state, EXPLANATIONS[event.code] ?? FAILED);
  }
}

/** The state once the stream has closed: one that closed early is said to be cut off. */
export function endAsk(state: AskState): AskState {
  return state.phase === 'done' || state.phase === 'failed' ? state : failAsk(state, CUT_OFF);
}

export type CiteSegment = { text: string } | { cite: number };

/** The answer's text with `[2]` and `[1, 3]` made into citations of the `count` sources. */
export function citeSegments(answer: string, count: number): CiteSegment[] {
  const segments: CiteSegment[] = [];
  let text = '';
  let from = 0;
  for (const match of answer.matchAll(/\[(\d+(?:\s*,\s*\d+)*)\]/g)) {
    const numbers = match[1]!.split(',').map(Number);
    if (!numbers.every((n) => n >= 1 && n <= count)) continue;
    text += answer.slice(from, match.index);
    if (text) segments.push({ text });
    segments.push(...numbers.map((cite) => ({ cite })));
    text = '';
    from = match.index + match[0].length;
  }
  text += answer.slice(from);
  if (text) segments.push({ text });
  return segments;
}
