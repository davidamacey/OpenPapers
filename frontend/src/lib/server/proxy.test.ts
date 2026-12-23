import { describe, expect, it } from 'vitest';
import { isForeignOrigin, mayProxy, pick, safeNext } from './proxy';

const id = '0192f0c1-2222-7333-8444-555566667777';

describe('mayProxy', () => {
  it.each([
    ['GET', '/v1/documents'],
    ['GET', `/v1/documents/${id}`],
    ['GET', `/v1/documents/${id}/file`],
    ['GET', `/v1/documents/${id}/pages`],
    ['GET', `/v1/documents/${id}/pages/3/image`],
    ['GET', `/v1/documents/${id}/email`],
    ['GET', `/v1/documents/${id}/sheet`],
    ['GET', `/v1/documents/${id}/events`],
    ['GET', `/v1/documents/${id}/versions`],
    ['POST', `/v1/documents/${id}/versions`],
    ['GET', `/v1/documents/${id}/activity`],
    ['GET', '/v1/links'],
    ['GET', '/v1/search'],
    ['POST', '/v1/uploads'],
    ['POST', '/v1/ask']
  ])('passes %s %s on', (method, path) => {
    expect(mayProxy(method, path)).toBe(true);
  });

  it.each([
    ['DELETE', `/v1/documents/${id}`],
    ['POST', `/v1/documents/${id}/links`],
    ['DELETE', `/v1/links/${id}`],
    ['POST', `/v1/documents/${id}/activity`],
    ['GET', '/v1/status'],
    ['GET', '/v1/suite/assets'],
    ['POST', '/v1/session/gate'],
    ['GET', `/v1/documents/${id}%2F..%2F..%2Fstatus`],
    ['GET', '/v1/documents/x/file'],
    ['GET', `/v1/documents/${id}/file/extra`]
  ])('refuses %s %s', (method, path) => {
    expect(mayProxy(method, path)).toBe(false);
  });
});

describe('isForeignOrigin', () => {
  it('lets a read and a same-host change through', () => {
    expect(isForeignOrigin('GET', 'https://evil.example', 'docs.example')).toBe(false);
    expect(isForeignOrigin('POST', 'https://docs.example', 'docs.example')).toBe(false);
    expect(isForeignOrigin('POST', null, 'docs.example')).toBe(false);
  });

  it.each(['https://evil.example', 'http://docs.example:8080', 'null'])(
    'refuses a change from %s',
    (origin) => {
      expect(isForeignOrigin('DELETE', origin, 'docs.example')).toBe(true);
    }
  );
});

describe('pick', () => {
  it('copies only the named headers', () => {
    const from = new Headers({ range: 'bytes=0-1', cookie: 'a=b' });
    expect([...pick(from, ['range', 'etag'])]).toEqual([['range', 'bytes=0-1']]);
  });
});

describe('safeNext', () => {
  it.each(['//evil.example', 'https://evil.example', '/\\evil', null, ''])(
    'sends %s home',
    (next) => {
      expect(safeNext(next)).toBe('/');
    }
  );

  it('keeps a path of this site', () => {
    expect(safeNext('/d/x?page=2')).toBe('/d/x?page=2');
  });
});
