import type { Status } from '#lib/api/types.ts';
import { readApi } from '#lib/server/api.ts';
import type { PageServerLoad } from './$types';

export const load: PageServerLoad = (event) => readApi<Status>(event, '/v1/status');
