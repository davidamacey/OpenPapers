/**
 * Sign-in through the household's gate (plan section 15.2). The web passes the gate's headers on;
 * the API believes them only beside the gate's secret.
 */
import { createHash } from 'node:crypto';

const IDENTITY = ['remote-user', 'remote-email', 'remote-name', 'remote-groups'] as const;

/** All that goes to the API's gate sign-in. */
export const GATE_HEADERS = [...IDENTITY, 'x-gate-secret'] as const;

/** Whether the request says who it is through the gate: a name and the gate's secret. */
export function fromGate(headers: Headers): boolean {
  return headers.has('remote-user') && headers.has('x-gate-secret');
}

/** Tells one visitor of the gate from another, and a change of their groups or name. */
export function identityMark(headers: Headers): string {
  const said = IDENTITY.map((name) => headers.get(name) ?? '');
  return createHash('sha256').update(JSON.stringify(said)).digest('base64url');
}

const ESCAPES: Record<string, string> = { '&': '&amp;', '"': '&quot;', '<': '&lt;', '>': '&gt;' };

/**
 * A page that sends the browser on to the gate's sign-out, or nothing when there is no such
 * address. A page and not a redirect: the CSP's `form-action 'self'` stops a redirect to another
 * origin after a form post in some browsers
 * (https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Content-Security-Policy/form-action).
 */
export function leavePage(address: string | undefined): Response | null {
  const url = URL.parse(address ?? '');
  if (url === null || (url.protocol !== 'https:' && url.protocol !== 'http:')) return null;
  const href = url.href.replace(/[&"<>]/g, (found) => ESCAPES[found] ?? found);
  return new Response(
    `<!doctype html><html lang="en"><meta charset="utf-8">` +
      `<meta http-equiv="refresh" content="0;url=${href}"><title>Signing out</title>` +
      `<p><a href="${href}">Finish signing out</a></p>`,
    { headers: { 'content-type': 'text/html; charset=utf-8', 'cache-control': 'no-store' } }
  );
}
