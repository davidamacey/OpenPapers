// Provenance: cases adapted from OpenSuite's frontend/src/lib/portal/sse.test.ts (commit 4752f1a).
import { describe, expect, it } from 'vitest';
import { readAskEvents } from './sse';

function streamOf(...chunks: (string | Uint8Array)[]): ReadableStream<Uint8Array> {
  const encoder = new TextEncoder();
  return new ReadableStream({
    start(controller) {
      for (const chunk of chunks) {
        controller.enqueue(typeof chunk === 'string' ? encoder.encode(chunk) : chunk);
      }
      controller.close();
    }
  });
}

async function collect(body: ReadableStream<Uint8Array>) {
  const events = [];
  for await (const event of readAskEvents(body)) events.push(event);
  return events;
}

describe('readAskEvents', () => {
  it('reads events split across chunks and skips keep-alive comments', async () => {
    const body = streamOf(
      ': ping\n\nevent: delta\r\ndata: {"te',
      'xt":"Hel"}\r\n\r',
      '\nevent: done\ndata: {}\n\n'
    );
    expect(await collect(body)).toEqual([{ type: 'delta', text: 'Hel' }, { type: 'done' }]);
  });

  it('keeps a character whole when its bytes are split', async () => {
    const bytes = new TextEncoder().encode('event: delta\ndata: {"text":"é"}\n\n');
    const cut = bytes.indexOf(0xc3) + 1;
    expect(await collect(streamOf(bytes.slice(0, cut), bytes.slice(cut)))).toEqual([
      { type: 'delta', text: 'é' }
    ]);
  });

  it('takes the type from the data when the event is unnamed', async () => {
    const body = streamOf('data: {"type":"delta","text":"a"}\n\n');
    expect(await collect(body)).toEqual([{ type: 'delta', text: 'a' }]);
  });

  it('ignores data that is not one of the events', async () => {
    const body = streamOf('data: not json\n\ndata: {"type":"other"}\n\ndata: null\n\n');
    expect(await collect(body)).toEqual([]);
  });
});
