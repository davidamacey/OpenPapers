import { error, type RequestEvent } from '@sveltejs/kit';
import { callApi } from '#lib/server/api.ts';
import { FORWARDED, mayProxy, passOn, pick } from '#lib/server/proxy.ts';
import type { RequestHandler } from './$types';

// Each longer than the API's own limit, so the API's message arrives first.
const TIMEOUTS_MS: [RegExp, number][] = [
  [/^\/v1\/uploads$/, 1_800_000],
  [/\/versions$/, 1_800_000],
  [/\/file$/, 600_000],
  [/\/events$/, 1_800_000],
  [/^\/v1\/ask$/, 150_000],
  [/./, 15_000]
];

async function proxy(event: RequestEvent): Promise<Response> {
  const { pathname, search } = event.url;
  const { method, headers, body, signal } = event.request;
  if (!mayProxy(method, pathname)) error(404, 'There is nothing here.');
  const timeout = TIMEOUTS_MS.find(([path]) => path.test(pathname))![1];
  const answer = await callApi(event, pathname + search, {
    method,
    headers: pick(headers, FORWARDED),
    // Streamed on as it arrives: an upload is never held in memory here.
    body,
    duplex: 'half',
    // A visitor who leaves stops the work.
    signal: AbortSignal.any([signal, AbortSignal.timeout(timeout)])
  });
  return passOn(answer);
}

export const GET: RequestHandler = proxy;
export const POST: RequestHandler = proxy;
