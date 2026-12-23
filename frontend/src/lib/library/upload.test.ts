import { describe, expect, it } from 'vitest';
import { uploadFile, type UploadRequest } from './upload';

class FakeXhr implements UploadRequest {
  upload: UploadRequest['upload'] = { onprogress: null };
  onload: (() => void) | null = null;
  onerror: (() => void) | null = null;
  status = 0;
  responseText = '';
  opened: string[] = [];
  headers: Record<string, string> = {};
  sent: FormData | null = null;
  open(method: string, url: string) {
    this.opened = [method, url];
  }
  setRequestHeader(name: string, value: string) {
    this.headers[name] = value;
  }
  send(body: FormData) {
    this.sent = body;
  }
  answer(status: number, body: unknown) {
    this.status = status;
    this.responseText = JSON.stringify(body);
    this.onload?.();
  }
}

const file = new File(['x'], 'bill.pdf');
const fields = { visibility: 'family', tags: ['car'], keepBoth: false };

function start() {
  const xhr = new FakeXhr();
  const seen: number[] = [];
  const result = uploadFile(
    file,
    fields,
    (share) => seen.push(share),
    () => xhr
  );
  return { xhr, seen, result };
}

describe('uploadFile', () => {
  it('posts the file and its choices and reports progress', async () => {
    const { xhr, seen, result } = start();
    expect(xhr.opened).toEqual(['POST', '/v1/uploads']);
    expect(xhr.sent?.get('visibility')).toBe('family');
    expect(xhr.sent?.getAll('tag')).toEqual(['car']);
    expect(xhr.sent?.has('keep_both')).toBe(false);
    xhr.upload.onprogress?.({ lengthComputable: true, loaded: 1, total: 4 });
    xhr.answer(202, { document: { id: 'd1', title: 'bill' }, state: 'processing' });
    expect(await result).toMatchObject({ outcome: 'accepted', document: { id: 'd1' } });
    expect(seen).toEqual([0.25]);
  });

  it('sends the file field last so the API reads the choices first', () => {
    const { xhr } = start();
    expect([...xhr.sent!.keys()].at(-1)).toBe('file');
  });

  it('names the existing document of a duplicate', async () => {
    const { xhr, result } = start();
    xhr.answer(409, { code: 'duplicate', message: 'Already here.', document: { id: 'd2' } });
    expect(await result).toEqual({
      outcome: 'duplicate',
      message: 'Already here.',
      document: { id: 'd2' }
    });
  });

  it.each([
    [413, { code: 'too_large', message: 'Too big.' }, 'Too big.'],
    [500, 'nonsense', 'The upload did not work.']
  ])('says why a %i answer failed', async (status, body, message) => {
    const { xhr, result } = start();
    xhr.answer(status, body);
    expect(await result).toEqual({ outcome: 'failed', message });
  });

  it('fails when the connection drops', async () => {
    const { xhr, result } = start();
    xhr.onerror?.();
    expect(await result).toEqual({ outcome: 'failed', message: 'The upload did not work.' });
  });
});
