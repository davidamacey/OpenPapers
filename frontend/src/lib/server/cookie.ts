import type { Cookies, RequestEvent } from '@sveltejs/kit';

const COOKIE = 'openpapers_session';
// Which gate visitor the session was made for.
const GATE_COOKIE = 'openpapers_gate';

export function sessionToken(cookies: Cookies): string | undefined {
  return cookies.get(COOKIE);
}

export function clearSession(cookies: Cookies): void {
  cookies.delete(COOKIE, { path: '/' });
  cookies.delete(GATE_COOKIE, { path: '/' });
}

export function gateMark(cookies: Cookies): string | undefined {
  return cookies.get(GATE_COOKIE);
}

/** `Set-Cookie` values that end both cookies, for an answer SvelteKit does not build. */
export function endedCookies(event: Pick<RequestEvent, 'request' | 'cookies'>): string[] {
  const options = { path: '/', maxAge: 0, secure: servedOverHttps(event) };
  return [COOKIE, GATE_COOKIE].map((name) => event.cookies.serialize(name, '', options));
}

/**
 * The home network is plain HTTP, and adapter-node assumes HTTPS unless told otherwise: the
 * browser's own Origin says which this page was served over.
 */
export function servedOverHttps(event: Pick<RequestEvent, 'request'>): boolean {
  return event.request.headers.get('origin')?.startsWith('https://') ?? false;
}

export function setSession(
  event: RequestEvent,
  token: string,
  expiresAt: string,
  mark?: string
): void {
  const options = {
    path: '/',
    httpOnly: true,
    // Lax, so a link from another app of the household arrives signed in.
    sameSite: 'lax',
    secure: servedOverHttps(event),
    expires: new Date(expiresAt)
  } as const;
  event.cookies.set(COOKIE, token, options);
  if (mark !== undefined) event.cookies.set(GATE_COOKIE, mark, options);
}
