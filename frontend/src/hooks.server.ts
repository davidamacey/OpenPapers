// Provenance: adapted from OpenSuite's frontend/src/hooks.server.ts (commit 4752f1a).
import { redirect } from '@sveltejs/kit';
import type { Handle } from '@sveltejs/kit/hooks';
import { OPENPAPERS_SIGNOUT_URL } from '$app/env/private';
import { endedCookies, sessionToken } from '#lib/server/cookie.ts';
import { fromGate, leavePage } from '#lib/server/gate.ts';
import { isForeignOrigin, safeNext } from '#lib/server/proxy.ts';
import { gateSignIn, signOut } from '#lib/server/session.ts';

/** Pages a visitor without a session may open: signing in, and a link somebody sent them. */
const OPEN = /^\/(signin$|s\/|healthz$)/;
/** Where the gate's sign-in has no business: a guest's link, which the gate lets through. */
const NOBODY = /^\/(s\/|healthz$)/;

function refuse(status: number, code: string, message: string): Response {
  return Response.json({ code, message }, { status });
}

/**
 * Refuse changes asked for by another site, sign in whom the gate vouches for, and send a visitor
 * without a session to sign in. The API checks the session itself; this only spares the visitor a
 * page that could not load.
 */
export const handle: Handle = async ({ event, resolve }) => {
  const { pathname, search } = event.url;
  const { method, headers } = event.request;
  if (isForeignOrigin(method, headers.get('origin'), headers.get('host') ?? '')) {
    return refuse(403, 'foreign_origin', 'The request is not from this site.');
  }
  if (fromGate(headers) && !NOBODY.test(pathname)) {
    // "Sign out" ends the gate's own session too, or the next page would sign in again.
    const leaving =
      method === 'POST' && pathname === '/signin' && search === '?/signout'
        ? leavePage(OPENPAPERS_SIGNOUT_URL)
        : null;
    if (leaving) {
      await signOut(event);
      for (const cookie of endedCookies(event)) leaving.headers.append('set-cookie', cookie);
      return leaving;
    }
    await gateSignIn(event);
    if (method === 'GET' && pathname === '/signin' && sessionToken(event.cookies)) {
      redirect(303, safeNext(event.url.searchParams.get('next')));
    }
  }
  if (!OPEN.test(pathname) && !sessionToken(event.cookies)) {
    if (pathname.startsWith('/v1/')) return refuse(401, 'signin_required', 'Please sign in.');
    redirect(303, `/signin?next=${encodeURIComponent(pathname + search)}`);
  }
  return resolve(event);
};
