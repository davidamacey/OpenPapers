// Provenance: adapted from OpenSuite's frontend/src/lib/server/session.ts (commit 4752f1a).
import type { RequestEvent } from '@sveltejs/kit';
import { callApi, refusalOf } from './api';
import { clearSession, sessionToken, setSession } from './cookie';

export type SignIn = { ok: true } | { ok: false; status: number; message: string };

/** Exchange a login for a session and keep its token in a cookie the page cannot read. */
export async function signIn(
  event: RequestEvent,
  login: string,
  password: string
): Promise<SignIn> {
  const answer = await callApi(event, '/v1/session', {
    method: 'POST',
    // Overwritten, never appended: the API limits sign-in attempts by this address.
    headers: {
      'content-type': 'application/json',
      'x-forwarded-for': event.getClientAddress()
    },
    body: JSON.stringify({ login, password })
  });
  if (!answer.ok) return { ok: false, status: answer.status, message: await refusalOf(answer) };
  // TODO-contract: the shape of the session answer.
  const session = (await answer.json()) as { token: string; expires_at: string };
  setSession(event, session.token, session.expires_at);
  return { ok: true };
}

export async function signOut(event: RequestEvent): Promise<void> {
  if (!sessionToken(event.cookies)) return;
  // The cookie goes even when the API cannot be told.
  await callApi(event, '/v1/session', { method: 'DELETE' }).catch(() => null);
  clearSession(event.cookies);
}
