import { describe, expect, it } from 'vitest';
import { uploadFile, uploadVersion, type UploadRequest } from './upload';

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
const fields = { visibility: 'family' as const, keepBoth: false };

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
  it('names every chosen tag', () => {
    const xhr = new FakeXhr();

    void uploadFile(
      new File(['x'], 'a.pdf'),
      { visibility: '', keepBoth: false, tags: ['one', 'two'] },
      () => {},
      () => xhr
    );

    expect(xhr.opened[1]).toBe('/v1/uploads?tag=one&tag=two');
  });

  it('posts the file, with its choices in the query, and reports progress', async () => {
    const { xhr, seen, result } = start();
    expect(xhr.opened).toEqual(['POST', '/v1/uploads?visibility=family']);
    expect([...xhr.sent!.keys()]).toEqual(['file']);
    xhr.upload.onprogress?.({ lengthComputable: true, loaded: 1, total: 4 });
    xhr.answer(202, { document: { id: 'd1', title: 'bill' }, state: 'new' });
    expect(await result).toMatchObject({ outcome: 'accepted', document: { id: 'd1' } });
    expect(seen).toEqual([0.25]);
  });

  it('leaves the visibility to the server and asks to keep both', () => {
    const xhr = new FakeXhr();
    void uploadFile(
      file,
      { visibility: '', keepBoth: true },
      () => {},
      () => xhr
    );
    expect(xhr.opened[1]).toBe('/v1/uploads?keep_both=true');
  });

  it('sends a new version to its document', () => {
    const xhr = new FakeXhr();
    void uploadVersion(
      'd1',
      file,
      () => {},
      () => xhr
    );
    expect(xhr.opened).toEqual(['POST', '/v1/documents/d1/versions']);
    expect([...xhr.sent!.keys()]).toEqual(['file']);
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
