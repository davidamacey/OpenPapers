<script lang="ts">
  import { resolve } from '$app/paths';
  import type { DocumentDetail, Tag, VersionList } from '#lib/api/types.ts';
  import Icon from '#lib/components/ui/Icon.svelte';
  import { dayOf, options, sizeOf, VISIBILITY } from '#lib/words.ts';
  import VersionsPanel from './VersionsPanel.svelte';

  let {
    document,
    versions,
    tags,
    allTags
  }: {
    document: DocumentDetail;
    versions: VersionList | null;
    tags: Tag[];
    allTags: Tag[];
  } = $props();

  const held = $derived(new Set(tags.map((tag) => tag.id)));
</script>

<dl class="grid grid-cols-[auto_minmax(0,1fr)] gap-x-3 gap-y-1.5 text-body">
  <dt class="text-fg-3">Owner</dt>
  <dd>{document.owner.name}</dd>
  <dt class="text-fg-3">Who can see it</dt>
  <dd>{VISIBILITY[document.visibility]}</dd>
  <dt class="text-fg-3">Added</dt>
  <dd>{dayOf(document.added_at)}</dd>
  <dt class="text-fg-3">Original file</dt>
  <dd class="break-words">
    <a
      class="text-accent-text underline"
      href="{resolve('/v1/[...path]', { path: `documents/${document.id}/file` })}?variant=original"
      data-sveltekit-reload
      download={document.filename}
    >
      {document.filename}
    </a>
    <span class="text-fg-3">({sizeOf(document.size_bytes)})</span>
  </dd>
</dl>

{#if document.can_edit}
  <form method="POST" action="?/edit" class="space-y-3 border-t border-line pt-4">
    <div>
      <label class="label" for="title">Title</label>
      <input class="input" id="title" name="title" value={document.title} required />
    </div>
    <div>
      <label class="label" for="date">Date</label>
      <input class="input" id="date" name="date" type="date" value={document.doc_date ?? ''} />
    </div>
    {#if document.can_manage}
      <input type="hidden" name="manage" value="yes" />
      <div>
        <label class="label" for="visibility">Who can see it</label>
        <select class="select" id="visibility" name="visibility" value={document.visibility}>
          {#each options(VISIBILITY) as option (option.value)}
            <option value={option.value}>{option.label}</option>
          {/each}
        </select>
      </div>
      <label class="flex min-h-8 items-center gap-2 text-body">
        <input type="checkbox" name="sensitive" checked={document.sensitive} />
        Sensitive: never used by Ask
      </label>
    {/if}
    <button class="btn btn-primary">Save</button>
  </form>

  <form method="POST" action="?/tags" class="space-y-3 border-t border-line pt-4">
    <fieldset>
      <legend class="label">Tags</legend>
      <div class="flex flex-wrap gap-x-4">
        {#each allTags as tag (tag.id)}
          <label class="flex min-h-8 items-center gap-2 text-body">
            <input type="checkbox" name="tag" value={tag.id} checked={held.has(tag.id)} />
            {tag.name}
          </label>
        {/each}
      </div>
    </fieldset>
    <div>
      <label class="label" for="new-tag">New tag</label>
      <input class="input" id="new-tag" name="new_tag" maxlength="100" />
    </div>
    <button class="btn">Save tags</button>
  </form>
{:else if tags.length}
  <div class="border-t border-line pt-4">
    <h2 class="label">Tags</h2>
    <ul class="flex flex-wrap gap-1.5">
      {#each tags as tag (tag.id)}
        <li class="chip">{tag.name}</li>
      {/each}
    </ul>
  </div>
{/if}

<VersionsPanel id={document.id} canEdit={document.can_edit} first={versions} />

{#if document.can_manage}
  <form method="POST" action="?/delete" class="border-t border-line pt-4">
    <button class="btn btn-danger"><Icon name="trash-2" /> Move to trash</button>
  </form>
{/if}
