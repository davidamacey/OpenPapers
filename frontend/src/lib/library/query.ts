/** What the address bar says to show: the same names on `/` and `/search`. */
const NAMES = ['q', 'scope', 'tag', 'kind', 'owner', 'year', 'sort'] as const;

export type FilterName = (typeof NAMES)[number];
export type Filters = Partial<Record<FilterName, string>>;

export const MAX_QUERY_CHARS = 500;

export function readFilters(params: Pick<URLSearchParams, 'get'>): Filters {
  const filters: Filters = {};
  for (const name of NAMES) {
    const value = params.get(name)?.slice(0, MAX_QUERY_CHARS);
    if (value) filters[name] = value;
  }
  return filters;
}

export function toParams(filters: Filters): URLSearchParams {
  const params = new URLSearchParams();
  for (const name of NAMES) {
    const value = filters[name];
    if (value) params.set(name, value);
  }
  return params;
}

/** The same filters as the API names them: a year is a date range there. */
export function apiParams({ year, ...filters }: Filters): URLSearchParams {
  const params = toParams(filters);
  if (year && /^\d{4}$/.test(year)) {
    params.set('from', `${year}-01-01`);
    params.set('to', `${year}-12-31`);
  }
  return params;
}

/** The filters after one chip is pressed: pressing the chosen one takes it away. */
export function withFilter(filters: Filters, name: FilterName, value: string): Filters {
  return { ...filters, [name]: filters[name] === value ? undefined : value };
}
