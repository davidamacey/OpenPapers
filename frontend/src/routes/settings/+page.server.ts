import type { HouseholdSettings, Me } from '#lib/api/types.ts';
import { changeApi, readApi } from '#lib/server/api.ts';
import type { Actions, PageServerLoad } from './$types';

export const load: PageServerLoad = async (event) => {
  const { data: me } = await readApi<Me>(event, '/v1/me');
  const admin = me?.role === 'admin';
  const household = admin
    ? await readApi<HouseholdSettings>(event, '/v1/household-settings')
    : null;
  // Null hides the control: a box shown unticked because it could not be read would mislead.
  return {
    admin,
    originals: household?.data?.purge_originals ?? null,
    problem: household?.problem ?? null
  };
};

export const actions: Actions = {
  ask: async (event) => {
    const form = await event.request.formData();
    return changeApi(event, 'PATCH', '/v1/me', { ask_enabled: form.has('ask_enabled') });
  },
  originals: async (event) => {
    const form = await event.request.formData();
    return changeApi(event, 'PUT', '/v1/household-settings', {
      purge_originals: form.has('purge_originals')
    });
  }
};
