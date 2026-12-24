// Provenance: adapted from OpenSuite's frontend/src/lib/server/api.ts (commit 4752f1a).
import { error, fail, redirect, type RequestEvent } from '@sveltejs/kit';
import { OPENPAPERS_API_URL } from '$app/env/private';
import type { Refusal } from '#lib/api/types.ts';
import { clearSession, sessionToken } from './cookie';

const TIMEOUT_MS = 10_000;
const SILENT = 'OpenPapers is not answering. Try again in a moment.';

function apiUrl(path: string): URL {
  return new URL(path, OPENPAPERS_API_URL || 'http://127.0.0.1:5874');
}

type Visitor = Pick<RequestEvent, 'request' | 'cookies'>;

/**
 * Call the API for a visitor: their session as the bearer token and their host for the links it
 * writes. A 502 is thrown when the API does not answer.
 */
export function callApi(
  event: Visitor,
  path: string,
  {
    headers,
    anonymous = false,
    ...init
  }: RequestInit & { duplex?: 'half'; anonymous?: boolean } = {}
): Promise<Response> {
  const sent = new Headers(headers);
  sent.set('x-forwarded-host', event.request.headers.get('host') ?? '');
  // A guest's call never carries the session of whoever else uses this browser.
  const token = anonymous ? undefined : sessionToken(event.cookies);
  if (token) sent.set('authorization', `Bearer ${token}`);
  return fetch(apiUrl(path), {
    signal: AbortSignal.timeout(TIMEOUT_MS),
    ...init,
    headers: sent
  }).catch(() => error(502, SILENT));
}

export type Answer<T> =
  { data: T; problem: null } | { data: null; problem: string; status: number };

/** The API's sentence for a refusal, or our own when it sent none. */
export async function refusalOf(answer: Response | null): Promise<string> {
  const body = (await answer?.json().catch(() => null)) as Refusal | null | undefined;
  return body?.message ?? SILENT;
}

/**
 * Read one answer for a page. An ended session goes back to sign-in; any other refusal becomes a
 * sentence for the page to show.
 */
export async function readApi<T>(event: RequestEvent, path: string): Promise<Answer<T>> {
  const answer = await callApi(event, path).catch(() => null);
  if (answer?.ok) return { data: (await answer.json()) as T, problem: null };
  if (answer?.status === 401) {
    clearSession(event.cookies);
    const next = event.url.pathname + event.url.search;
    redirect(303, `/signin?next=${encodeURIComponent(next)}`);
  }
  // The status only: a path or a body could hold what was searched for.
  console.error(`the API ${answer ? `answered ${answer.status}` : 'does not answer'}`);
  return { data: null, problem: await refusalOf(answer), status: answer?.status ?? 502 };
}

/** Make one change for a form action: the refusal is shown by the page. */
export async function changeApi(
  event: Visitor,
  method: 'POST' | 'PATCH' | 'PUT' | 'DELETE',
  path: string,
  body?: unknown
) {
  const answer = await callApi(event, path, {
    method,
    headers: { 'content-type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body)
  });
  if (!answer.ok) return fail(answer.status, { problem: await refusalOf(answer) });
  return { done: true, answer: answer.status === 204 ? null : ((await answer.json()) as unknown) };
}
