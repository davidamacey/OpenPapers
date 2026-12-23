import type { DocumentPage, LinkList } from '#lib/api/types.ts';
import { changeApi, readApi } from '#lib/server/api.ts';
import type { Actions, PageServerLoad } from './$types';

export const load: PageServerLoad = async (event) => {
  const [links, shared] = await Promise.all([
    readApi<LinkList>(event, '/v1/links'),
    readApi<DocumentPage>(event, '/v1/documents?scope=shared')
  ]);
  return { links, shared };
};

export const actions: Actions = {
  revoke: async (event) => {
    const id = encodeURIComponent(String((await event.request.formData()).get('id') ?? ''));
    return changeApi(event, 'DELETE', `/v1/links/${id}`);
  }
};
