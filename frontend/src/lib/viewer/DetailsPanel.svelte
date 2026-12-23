<script lang="ts">
  import { resolve } from '$app/paths';
  import type { DocumentDetail, Tag, Version } from '#lib/api/types.ts';
  import { dayOf, options, sizeOf, VISIBILITY } from '#lib/words.ts';

  let {
    document,
    versions,
    tags,
    allTags
  }: { document: DocumentDetail; versions: Version[]; tags: Tag[]; allTags: Tag[] } = $props();

  const held = $derived(new Set(tags.map((tag) => tag.id)));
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

{#if document.can_edit}
  <form method="POST" action="?/tags" class="stack">
    <fieldset>
      <legend>Tags</legend>
      {#each allTags as tag (tag.id)}
        <label>
          <input type="checkbox" name="tag" value={tag.id} checked={held.has(tag.id)} />
          {tag.name}
        </label>
      {/each}
    </fieldset>
    <label for="new-tag">New tag</label>
    <input id="new-tag" name="new_tag" maxlength="100" />
    <button class="chip">Save tags</button>
  </form>
{:else if tags.length}
  <h2>Tags</h2>
  <ul>
    {#each tags as tag (tag.id)}
      <li>{tag.name}</li>
    {/each}
  </ul>
{/if}

{#if versions.length > 1}
  <h2>Versions</h2>
  <ul>
    {#each versions as version (version.id)}
      <li>
        {version.version_no}. {version.filename} · {dayOf(version.created_at)}
      </li>
    {/each}
  </ul>
{/if}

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

  h2,
  legend {
    font-size: 1rem;
  }

  fieldset {
    margin: 0;
    padding: 0;
    border: 0;
  }

  fieldset label {
    display: flex;
    align-items: center;
    gap: 0.5rem;
    min-height: 2.75rem;
  }
</style>
