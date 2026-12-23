import type { Me, SourceList } from '#lib/api/types.ts';
import { changeApi, readApi } from '#lib/server/api.ts';
import type { Actions, PageServerLoad } from './$types';

export const load: PageServerLoad = async (event) => {
  const { data: me } = await readApi<Me>(event, '/v1/me');
  const sources =
    me?.role === 'admin' ? (await readApi<SourceList>(event, '/v1/sources')).data : null;
  return { sources };
};

export const actions: Actions = {
  ask: async (event) => {
    const form = await event.request.formData();
    return changeApi(event, 'PATCH', '/v1/me', { ask_enabled: form.has('ask_enabled') });
  },
  scan: async (event) => {
    const id = encodeURIComponent(String((await event.request.formData()).get('id') ?? ''));
    return changeApi(event, 'POST', `/v1/sources/${id}/scan`);
  }
};
