import type { SourceList } from '#lib/api/types.ts';
import { changeApi, readApi } from '#lib/server/api.ts';
import type { Actions, PageServerLoad } from './$types';

export const load: PageServerLoad = (event) => readApi<SourceList>(event, '/v1/sources');

const idOf = (form: FormData) => encodeURIComponent(String(form.get('id') ?? ''));

export const actions: Actions = {
  add: async (event) => {
    const form = await event.request.formData();
    return changeApi(event, 'POST', '/v1/sources', {
      kind: form.get('kind'),
      name: form.get('name'),
      root: form.get('root'),
      visibility: form.get('visibility')
    });
  },
  change: async (event) => {
    const form = await event.request.formData();
    return changeApi(event, 'PATCH', `/v1/sources/${idOf(form)}`, {
      enabled: form.has('enabled'),
      visibility: form.get('visibility')
    });
  },
  scan: async (event) => {
    const form = await event.request.formData();
    return changeApi(event, 'POST', `/v1/sources/${idOf(form)}/scan`);
  }
};
