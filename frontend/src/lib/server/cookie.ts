import type { Cookies, RequestEvent } from '@sveltejs/kit';

const COOKIE = 'openpapers_session';

export function sessionToken(cookies: Cookies): string | undefined {
  return cookies.get(COOKIE);
}

export function clearSession(cookies: Cookies): void {
  cookies.delete(COOKIE, { path: '/' });
}

/**
 * The home network is plain HTTP, and adapter-node assumes HTTPS unless told otherwise: the
 * browser's own Origin says which this page was served over.
 */
export function servedOverHttps(event: Pick<RequestEvent, 'request'>): boolean {
  return event.request.headers.get('origin')?.startsWith('https://') ?? false;
}

export function setSession(event: RequestEvent, token: string, expiresAt: string): void {
  event.cookies.set(COOKIE, token, {
    path: '/',
    httpOnly: true,
    // Lax, so a link from another app of the household arrives signed in.
    sameSite: 'lax',
    secure: servedOverHttps(event),
    expires: new Date(expiresAt)
  });
}
