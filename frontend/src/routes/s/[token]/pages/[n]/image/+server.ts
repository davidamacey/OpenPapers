import { error } from '@sveltejs/kit';
import { linkPath, passGuest } from '#lib/server/guest.ts';
import type { RequestHandler } from './$types';

export const GET: RequestHandler = (event) => {
  const { token, n } = event.params;
  if (!/^\d{1,6}$/.test(n)) error(404, 'There is no such page.');
  return passGuest(event, `${linkPath(token)}/pages/${n}/image${event.url.search}`);
};
