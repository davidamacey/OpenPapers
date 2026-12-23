import type { DocumentList, TagList, YearList } from '#lib/api/types.ts';
import { apiParams, readFilters } from '#lib/library/query.ts';
import { readApi } from '#lib/server/api.ts';
import type { PageServerLoad } from './$types';

export const load: PageServerLoad = async (event) => {
  const filters = readFilters(event.url.searchParams);
  const [answer, tags, years] = await Promise.all([
    readApi<DocumentList>(event, `/v1/documents?${apiParams(filters)}`),
    readApi<TagList>(event, '/v1/tags'),
    readApi<YearList>(event, '/v1/library/years')
  ]);
  return {
    filters,
    tags: tags.data?.items ?? [],
    years: years.data?.years ?? [],
    ...answer
  };
};
