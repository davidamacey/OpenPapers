import { linkPath, passGuest } from '#lib/server/guest.ts';
import type { RequestHandler } from './$types';

export const GET: RequestHandler = (event) =>
  passGuest(event, `${linkPath(event.params.token)}/file`);
