import type { DocumentList, HouseholdSettings } from '#lib/api/types.ts';
import { changeApi, readApi } from '#lib/server/api.ts';
import type { Actions, PageServerLoad } from './$types';

export const load: PageServerLoad = async (event) => {
  const list = await readApi<DocumentList>(event, '/v1/documents?scope=trash');
  const household = await readApi<HouseholdSettings>(event, '/v1/household-settings');
  return { ...list, originals: household.data?.purge_originals ?? null };
};

export const actions: Actions = {
  restore: async (event) => {
    const id = encodeURIComponent(String((await event.request.formData()).get('id') ?? ''));
    return changeApi(event, 'POST', `/v1/documents/${id}/restore`);
  }
};
