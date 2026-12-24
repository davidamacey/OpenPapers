import type { Me } from '#lib/api/types.ts';
import { readApi } from '#lib/server/api.ts';
import { sessionToken } from '#lib/server/cookie.ts';
import type { LayoutServerLoad } from './$types';

export const load: LayoutServerLoad = async (event) => {
  // A guest's link is its own world, even in a signed-in browser.
  const guest = event.route.id?.startsWith('/s/') ?? false;
  const signedIn = !guest && event.route.id !== '/signin' && Boolean(sessionToken(event.cookies));
  return { guest, me: signedIn ? (await readApi<Me>(event, '/v1/me')).data : null };
};
