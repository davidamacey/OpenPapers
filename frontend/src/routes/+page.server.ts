import type { DocumentList } from '#lib/api/types.ts';
import { apiParams, readFilters } from '#lib/library/query.ts';
import { readApi } from '#lib/server/api.ts';
import type { PageServerLoad } from './$types';

export const load: PageServerLoad = async (event) => {
  const filters = readFilters(event.url.searchParams);
  const answer = await readApi<DocumentList>(event, `/v1/documents?${apiParams(filters)}`);
  return { filters, ...answer };
};
