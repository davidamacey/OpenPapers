import type { AskEvent } from '#lib/api/types.ts';

const TYPES = new Set<unknown>(['citations', 'delta', 'cite', 'done', 'error']);

type Message = { event: string; data: string };

/** Server-sent events out of decoded text, per the HTML standard's "event stream" rules. */
async function* readMessages(text: ReadableStream<string>): AsyncGenerator<Message, void> {
  const reader = text.getReader();
  let buffer = '';
  let event = '';
  let data: string[] = [];
  try {
    for (;;) {
      const { done, value } = await reader.read();
      if (done) return;
      buffer += value;
      // A CR at the end may be half of a CR LF: keep it for the next piece.
      const lines = buffer.split(/\r\n|\n|\r(?!$)/);
      buffer = lines.pop()!;
      for (const line of lines.map((l) => l.replace(/\r$/, ''))) {
        if (line === '') {
          if (data.length) yield { event, data: data.join('\n') };
          event = '';
          data = [];
          continue;
        }
        const colon = line.indexOf(':');
        const field = colon < 0 ? line : line.slice(0, colon);
        const rest = colon < 0 ? '' : line.slice(colon + 1).replace(/^ /, '');
        if (field === 'event') event = rest;
        else if (field === 'data') data.push(rest);
      }
    }
  } finally {
    await reader.cancel();
  }
}

function parse({ event, data }: Message): AskEvent | null {
  try {
    const value = JSON.parse(data) as Record<string, unknown> | null;
    if (!value) return null;
    const type = event || value.type;
    return TYPES.has(type) ? ({ ...value, type } as AskEvent) : null;
  } catch {
    return null;
  }
}

/** The events of an Ask answer. A question is a POST, which `EventSource` cannot send. */
export async function* readAskEvents(
  body: ReadableStream<Uint8Array>
): AsyncGenerator<AskEvent, void> {
  const text = body.pipeThrough(
    new TextDecoderStream() as ReadableWritablePair<string, Uint8Array>
  );
  for await (const message of readMessages(text)) {
    const event = parse(message);
    if (event) yield event;
  }
}
