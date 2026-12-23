import { render } from 'svelte/server';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { actions, load } from '../../routes/settings/+page.server';
import { load as loadTrash } from '../../routes/trash/+page.server';
import { trashNotice } from '../words';
import OriginalsSetting from './OriginalsSetting.svelte';

type Call = { method: string; path: string; body: unknown };

// The API as far as these pages ask it, remembering what was sent.
function api(role: 'admin' | 'member', purge: boolean): Call[] {
  const calls: Call[] = [];
  vi.stubGlobal('fetch', async (url: URL, init: RequestInit) => {
    const body = init.body ? (JSON.parse(String(init.body)) as unknown) : null;
    calls.push({ method: init.method ?? 'GET', path: url.pathname, body });
    const answers: Record<string, unknown> = {
      '/v1/me': { role },
      '/v1/household-settings': { purge_originals: purge },
      '/v1/documents': { items: [], next_cursor: null }
    };
    return Response.json(answers[url.pathname]);
  });
  return calls;
}

function visit(form?: Record<string, string>) {
  const url = new URL('http://localhost/settings');
  const body = form && new URLSearchParams(form);
  return {
    url,
    request: new Request(url, body ? { method: 'POST', body } : {}),
    cookies: { get: () => 'token', delete: () => {} }
  } as never;
}

afterEach(() => vi.unstubAllGlobals());

describe('the control for deleting originals', () => {
  it.each([true, false])('shows the box as the household has it: %s', (purge) => {
    const { body } = render(OriginalsSetting, { props: { purge } });

    expect(body).toContain('action="?/originals"');
    expect(/<input[^>]*name="purge_originals"[^>]*\schecked/.test(body)).toBe(purge);
    expect(body).toContain(
      'Files in mounted library folders are never deleted; only the copies OpenPapers stored are removed.'
    );
  });

  it('is loaded for an admin', async () => {
    api('admin', true);

    expect(await load(visit())).toMatchObject({ admin: true, originals: true, problem: null });
  });

  it('is not asked for on behalf of anybody else', async () => {
    const calls = api('member', true);

    expect(await load(visit())).toMatchObject({ admin: false, originals: null });
    expect(calls.map((call) => call.path)).toEqual(['/v1/me']);
  });

  it.each([
    [{ purge_originals: 'on' }, true],
    [{}, false]
  ] as const)('saves %j as %s', async (form, wanted) => {
    const calls = api('admin', !wanted);

    await actions.originals?.(visit(form));

    expect(calls).toEqual([
      { method: 'PUT', path: '/v1/household-settings', body: { purge_originals: wanted } }
    ]);
  });
});

describe('what the trash says is removed', () => {
  it('follows the household setting', async () => {
    for (const purge of [true, false]) {
      api('member', purge);
      expect(await loadTrash(visit())).toMatchObject({ originals: purge, data: { items: [] } });
    }
  });

  it('names the originals, kept or deleted, and neither when it is not known', () => {
    expect(trashNotice(false)).toContain('The original files OpenPapers stored are kept.');
    expect(trashNotice(true)).toContain('with the original files OpenPapers stored');
    expect(trashNotice(true)).toContain('mounted library folders are never deleted');
    expect(trashNotice(null)).toBe('What is here is removed for good after 30 days.');
  });
});
