<script lang="ts">
  import { resolve } from '$app/paths';
  import type { DocumentDetail, Version } from '#lib/api/types.ts';
  import { dayOf, sizeOf } from '#lib/words.ts';

  let { document, versions }: { document: DocumentDetail; versions: Version[] } = $props();
</script>

<dl class="soft">
  <dt>Owner</dt>
  <dd>{document.owner_name}</dd>
  <dt>Who can see it</dt>
  <dd>{document.visibility_label}</dd>
  <dt>Added</dt>
  <dd>{dayOf(document.added_at)} from {document.source_name}</dd>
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
    <input id="date" name="date" type="date" value={document.date ?? ''} />
    <label for="tags">Tags, separated by commas</label>
    <input id="tags" name="tags" value={document.tags.join(', ')} />
    <button class="chip primary">Save</button>
  </form>
{/if}

{#if versions.length > 1}
  <h2>Versions</h2>
  <ul>
    {#each versions as version (version.version_no)}
      <li>
        {version.version_no}. {version.filename} · {version.created_by_name},
        {dayOf(version.created_at)}
      </li>
    {/each}
  </ul>
{/if}

{#if document.can_delete}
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

  h2 {
    font-size: 1rem;
  }
</style>
