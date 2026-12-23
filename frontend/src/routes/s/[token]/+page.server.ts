import { fail } from '@sveltejs/kit';
import type { GuestDocument } from '#lib/api/types.ts';
import { callApi, refusalOf } from '#lib/server/api.ts';
import { callGuest, linkPath, setGuest } from '#lib/server/guest.ts';
import type { Actions, PageServerLoad } from './$types';

export const load: PageServerLoad = async (event) => {
  const answer = await callGuest(event, `${linkPath(event.params.token)}/document`);
  const document = answer.ok ? ((await answer.json()) as GuestDocument) : null;
  return { token: event.params.token, document };
};

export const actions: Actions = {
  // Opening is a press, not a visit: a link preview must not use up the link.
  open: async (event) => {
    const { token } = event.params;
    const form = await event.request.formData();
    const answer = await callApi(event, `${linkPath(token)}/open`, {
      method: 'POST',
      anonymous: true,
      headers: {
        'content-type': 'application/json',
        'x-forwarded-for': event.getClientAddress()
      },
      body: JSON.stringify({ passphrase: String(form.get('passphrase') ?? '') || undefined })
    });
    if (!answer.ok) return fail(answer.status, { problem: await refusalOf(answer) });
    // TODO-contract: the shape of the answer to opening a link.
    const opened = (await answer.json()) as { token: string; expires_at: string };
    setGuest(event, token, opened.token, opened.expires_at);
    return { problem: null };
  }
};
