import { EventSourceParserStream } from 'eventsource-parser/stream';
import type { AskEvent } from '#lib/api/types.ts';

const TYPES = new Set<unknown>(['citations', 'delta', 'cite', 'done', 'error']);

type Message = { event?: string; data: string };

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
  const reader = body
    .pipeThrough(new TextDecoderStream() as ReadableWritablePair<string, Uint8Array>)
    .pipeThrough(new EventSourceParserStream())
    .getReader();
  try {
    for (;;) {
      const { done, value } = await reader.read();
      if (done) return;
      const event = parse(value);
      if (event) yield event;
    }
  } finally {
    await reader.cancel();
  }
}
