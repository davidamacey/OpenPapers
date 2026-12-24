import type { TagList } from '#lib/api/types.ts';
import { readApi } from '#lib/server/api.ts';
import type { PageServerLoad } from './$types';

export const load: PageServerLoad = async (event) => {
  const answer = await readApi<TagList>(event, '/v1/tags');
  return { tags: answer.data?.items ?? [] };
};
