import { error, redirect } from '@sveltejs/kit';
import type {
  ActivityList,
  ChunkAnchor,
  DocumentDetail,
  Email,
  PageList,
  LinkCreated,
  ShareList,
  Tag,
  TagList,
  VersionList
} from '#lib/api/types.ts';
import { changeApi, readApi } from '#lib/server/api.ts';
import { readAnchor } from '#lib/viewer/anchor.ts';
import type { Actions, PageServerLoad } from './$types';

function documentPath(id: string): string {
  if (!/^[0-9a-fA-F-]{36}$/.test(id)) error(404, 'There is no such document.');
  return `/v1/documents/${id}`;
}

export const load: PageServerLoad = async (event) => {
  const path = documentPath(event.params.id);
  const document = await readApi<DocumentDetail>(event, path);
  if (!document.data) error(document.status, document.problem);
  const anchor = readAnchor(event.url.searchParams);
  const optional = async <T>(wanted: boolean, url: string) =>
    wanted ? (await readApi<T>(event, url)).data : null;
  const [pages, versions, chunk, email, shares, tags, allTags, activity] = await Promise.all([
    optional<PageList>(true, `${path}/pages`),
    optional<VersionList>(true, `${path}/versions`),
    optional<ChunkAnchor>(
      anchor.chunk !== null,
      `${path}/chunks/${encodeURIComponent(anchor.chunk ?? '')}`
    ),
    optional<Email>(document.data.kind === 'email', `${path}/email`),
    optional<ShareList>(document.data.can_edit, `${path}/shares`),
    optional<TagList>(true, `${path}/tags`),
    optional<TagList>(document.data.can_edit, '/v1/tags'),
    optional<ActivityList>(document.data.can_manage, `${path}/activity`)
  ]);
  return {
    document: document.data,
    anchor,
    pages,
    versions,
    chunk,
    email,
    shares,
    tags: tags?.items ?? [],
    allTags: allTags?.items ?? [],
    activity
  };
};

const text = (form: FormData, name: string) => String(form.get(name) ?? '').trim();

export const actions: Actions = {
  edit: async (event) => {
    const form = await event.request.formData();
    return changeApi(event, 'PATCH', documentPath(event.params.id), {
      title: text(form, 'title'),
      doc_date: text(form, 'date') || null,
      // Left out by the form for somebody who may not change them.
      visibility: text(form, 'visibility') || undefined,
      sensitive: form.has('manage') ? form.has('sensitive') : undefined
    });
  },
  tags: async (event) => {
    const form = await event.request.formData();
    const chosen = form.getAll('tag').map(String);
    const name = text(form, 'new_tag');
    if (name) {
      const made = await changeApi(event, 'POST', '/v1/tags', { name });
      if (!('done' in made)) return made;
      chosen.push((made.answer as Tag).id);
    }
    return changeApi(event, 'PUT', `${documentPath(event.params.id)}/tags`, { tag_ids: chosen });
  },
  delete: async (event) => {
    const result = await changeApi(event, 'DELETE', documentPath(event.params.id));
    if ('done' in result) redirect(303, '/trash');
    return result;
  },
  reprocess: (event) => changeApi(event, 'POST', `${documentPath(event.params.id)}/reprocess`),
  share: async (event) => {
    const form = await event.request.formData();
    // The choice is "person:<id>" or "team:<key>".
    const [type, id] = text(form, 'grantee').split(':');
    return changeApi(event, 'POST', `${documentPath(event.params.id)}/shares`, {
      [type === 'team' ? 'team' : 'person_id']: id,
      permission: text(form, 'permission')
    });
  },
  unshare: async (event) => {
    const [type, id] = text(await event.request.formData(), 'grantee').split(':');
    const query = new URLSearchParams({ [type === 'team' ? 'team' : 'person_id']: id ?? '' });
    return changeApi(event, 'DELETE', `${documentPath(event.params.id)}/shares?${query}`);
  },
  link: async (event) => {
    const form = await event.request.formData();
    const result = await changeApi(event, 'POST', `${documentPath(event.params.id)}/links`, {
      expires_in_days: Number(text(form, 'days')),
      passphrase: text(form, 'passphrase') || undefined,
      allow_download: form.has('download'),
      max_uses: Number(text(form, 'max_uses')) || undefined
    });
    if (!('done' in result)) return result;
    // Shown once: only the token's hash is kept.
    const { token } = result.answer as LinkCreated;
    return { done: true, link: `${event.url.origin}/s/${token}` };
  }
};
