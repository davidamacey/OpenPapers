import type { Me } from '#lib/api/types.ts';
import { changeApi, readApi } from '#lib/server/api.ts';
import type { Actions, PageServerLoad } from './$types';

export const load: PageServerLoad = async (event) => {
  const { data: me } = await readApi<Me>(event, '/v1/me');
  return { admin: me?.role === 'admin' };
};

export const actions: Actions = {
  ask: async (event) => {
    const form = await event.request.formData();
    return changeApi(event, 'PATCH', '/v1/me', { ask_enabled: form.has('ask_enabled') });
  }
};
