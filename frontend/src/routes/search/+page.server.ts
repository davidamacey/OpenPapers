import type { SearchPage } from '#lib/api/types.ts';
import { apiParams, readFilters } from '#lib/library/query.ts';
import { readApi } from '#lib/server/api.ts';
import type { PageServerLoad } from './$types';

export const load: PageServerLoad = async (event) => {
  const filters = readFilters(event.url.searchParams);
  if (!filters.q) return { filters, data: null, problem: null };
  return {
    filters,
    ...(await readApi<SearchPage>(event, `/v1/search?${apiParams(filters)}`))
  };
};
