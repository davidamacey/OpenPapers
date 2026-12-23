import { json } from '@sveltejs/kit';
import type { GuestDocument } from '#lib/api/types.ts';
import { callGuest, linkPath } from '#lib/server/guest.ts';
import { passOn } from '#lib/server/proxy.ts';
import type { RequestHandler } from './$types';

/** The pages after the first: the guest's document answer carries them by cursor. */
export const GET: RequestHandler = async (event) => {
  const path = `${linkPath(event.params.token)}/document${event.url.search}`;
  const answer = await callGuest(event, path);
  if (!answer.ok) return passOn(answer);
  return json(((await answer.json()) as GuestDocument).pages);
};
