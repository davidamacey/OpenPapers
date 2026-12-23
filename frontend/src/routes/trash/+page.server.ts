import type { DocumentList } from '#lib/api/types.ts';
import { changeApi, readApi } from '#lib/server/api.ts';
import type { Actions, PageServerLoad } from './$types';

export const load: PageServerLoad = (event) =>
  readApi<DocumentList>(event, '/v1/documents?scope=trash');

export const actions: Actions = {
  restore: async (event) => {
    const id = encodeURIComponent(String((await event.request.formData()).get('id') ?? ''));
    return changeApi(event, 'POST', `/v1/documents/${id}/restore`);
  }
};
