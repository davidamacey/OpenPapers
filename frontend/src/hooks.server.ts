// Provenance: adapted from OpenSuite's frontend/src/hooks.server.ts (commit 4752f1a).
import { redirect } from '@sveltejs/kit';
import type { Handle } from '@sveltejs/kit/hooks';
import { sessionToken } from '#lib/server/cookie.ts';
import { isForeignOrigin } from '#lib/server/proxy.ts';

/** Pages a visitor without a session may open: signing in, and a link somebody sent them. */
const OPEN = /^\/(signin$|s\/|healthz$)/;

function refuse(status: number, code: string, message: string): Response {
  return Response.json({ code, message }, { status });
}

/**
 * Refuse changes asked for by another site, and send a visitor without a session to sign in. The
 * API checks the session itself; this only spares the visitor a page that could not load.
 */
export const handle: Handle = async ({ event, resolve }) => {
  const { pathname, search } = event.url;
  const { method, headers } = event.request;
  if (isForeignOrigin(method, headers.get('origin'), headers.get('host') ?? '')) {
    return refuse(403, 'foreign_origin', 'The request is not from this site.');
  }
  if (!OPEN.test(pathname) && !sessionToken(event.cookies)) {
    if (pathname.startsWith('/v1/')) return refuse(401, 'signin_required', 'Please sign in.');
    redirect(303, `/signin?next=${encodeURIComponent(pathname + search)}`);
  }
  return resolve(event);
};
