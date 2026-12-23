import type { DuplicateList } from '#lib/api/types.ts';
import { changeApi, readApi } from '#lib/server/api.ts';
import type { Actions, PageServerLoad } from './$types';

export const load: PageServerLoad = (event) => {
  const cursor = event.url.searchParams.get('cursor');
  const query = cursor ? `?${new URLSearchParams({ cursor })}` : '';
  return readApi<DuplicateList>(event, `/v1/duplicates${query}`);
};

async function pairAction(
  event: Parameters<Actions['dismiss']>[0],
  action: 'dismiss' | 'make-version'
) {
  const id = encodeURIComponent(String((await event.request.formData()).get('id') ?? ''));
  return changeApi(event, 'POST', `/v1/duplicates/${id}/${action}`);
}

export const actions: Actions = {
  dismiss: (event) => pairAction(event, 'dismiss'),
  version: (event) => pairAction(event, 'make-version')
};
