import { error, type RequestEvent } from '@sveltejs/kit';
import { callApi } from './api';
import { servedOverHttps } from './cookie';
import { FORWARDED, passOn, pick } from './proxy';

const COOKIE = 'openpapers_link';
const FILE_TIMEOUT_MS = 600_000;

/** A link's token as it may stand in a path. */
export function linkPath(token: string): string {
  if (!/^[A-Za-z0-9_-]{1,200}$/.test(token)) error(404, 'This link does not exist.');
  return `/v1/public/links/${token}`;
}

export function setGuest(event: RequestEvent, token: string, session: string, expiresAt: string) {
  event.cookies.set(COOKIE, session, {
    // Only this one link's pages get it.
    path: `/s/${token}`,
    httpOnly: true,
    sameSite: 'lax',
    secure: servedOverHttps(event),
    expires: new Date(expiresAt)
  });
}

/** Call a guest route with the link's own cookie, never the visitor's session. */
export function callGuest(event: RequestEvent, path: string, headers = new Headers()) {
  const session = event.cookies.get(COOKIE);
  if (session) headers.set('cookie', `${COOKIE}=${encodeURIComponent(session)}`);
  return callApi(event, path, {
    anonymous: true,
    headers,
    signal: AbortSignal.any([event.request.signal, AbortSignal.timeout(FILE_TIMEOUT_MS)])
  });
}

/** Hand a guest's file or page image through. */
export async function passGuest(event: RequestEvent, path: string): Promise<Response> {
  const answer = await callGuest(event, path, pick(event.request.headers, FORWARDED));
  return passOn(answer);
}
