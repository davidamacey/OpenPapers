<script lang="ts">
  import { resolve } from '$app/paths';
  import type { DocumentDetail, VersionList } from '#lib/api/types.ts';
  import { dayOf, options, sizeOf, VISIBILITY } from '#lib/words.ts';
  import VersionsPanel from './VersionsPanel.svelte';

  let { document, versions }: { document: DocumentDetail; versions: VersionList | null } = $props();
</script>

<dl class="soft">
  <dt>Owner</dt>
  <dd>{document.owner.name}</dd>
  <dt>Who can see it</dt>
  <dd>{VISIBILITY[document.visibility]}</dd>
  <dt>Added</dt>
  <dd>{dayOf(document.added_at)}</dd>
  <dt>Original file</dt>
  <dd>
    <a
      href="{resolve('/v1/[...path]', { path: `documents/${document.id}/file` })}?variant=original"
      data-sveltekit-reload
      download={document.filename}
    >
      {document.filename}
    </a>
    ({sizeOf(document.size_bytes)})
  </dd>
</dl>

{#if document.can_edit}
  <form method="POST" action="?/edit" class="stack">
    <label for="title">Title</label>
    <input id="title" name="title" value={document.title} required />
    <label for="date">Date</label>
    <input id="date" name="date" type="date" value={document.doc_date ?? ''} />
    {#if document.can_manage}
      <input type="hidden" name="manage" value="yes" />
      <label for="visibility">Who can see it</label>
      <select id="visibility" name="visibility" value={document.visibility}>
        {#each options(VISIBILITY) as option (option.value)}
          <option value={option.value}>{option.label}</option>
        {/each}
      </select>
      <label>
        <input type="checkbox" name="sensitive" checked={document.sensitive} />
        Sensitive: never used by Ask
      </label>
    {/if}
    <button class="chip primary">Save</button>
  </form>
{/if}

<VersionsPanel id={document.id} canEdit={document.can_edit} first={versions} />

{#if document.can_manage}
  <form method="POST" action="?/delete"><button class="chip">Move to trash</button></form>
{/if}

<style>
  dd {
    margin: 0 0 0.5rem;
    color: var(--text);
    overflow-wrap: anywhere;
  }

  a {
    color: var(--accent);
  }

  .stack {
    padding: 0 0 1rem;
  }
</style>
