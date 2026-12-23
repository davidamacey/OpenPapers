<script lang="ts">
  import type { Source, Visibility } from '#lib/api/types.ts';
  import Page from '#lib/components/Page.svelte';
  import { dayOf, options } from '#lib/words.ts';

  let { data, form } = $props();

  const KIND: Record<Source['kind'], string> = {
    library: 'Folder, read in place',
    scanner: "Scanner's folder",
    mail: 'Mailbox'
  };
  const WHO: Record<Visibility, string> = {
    private: 'Only the owner',
    family: 'Family',
    household: 'Family and Kids'
  };
</script>

<Page title="Folders and mail" problem={form?.problem ?? data.problem}>
  {#if data.data}
    <ul class="grid">
      {#each data.data.items as source (source.id)}
        <li class="panel stack">
          <strong>{source.name}</strong>
          <span class="soft">{KIND[source.kind]} {source.root ?? ''}</span>
          <span class="soft">
            {source.last_scan_at ? `Last read ${dayOf(source.last_scan_at)}` : 'Not read yet'}
            {#if source.waiting}, {source.waiting} waiting{/if}
            {#if source.refused}, {source.refused} refused{/if}
          </span>
          {#if source.scan_state && source.scan_state !== 'ok'}
            <span class={source.scan_state === 'scanning' ? 'soft' : 'problem'}>
              {source.scan_state}
            </span>
          {/if}
          <form method="POST" action="?/change" class="row">
            <input type="hidden" name="id" value={source.id} />
            <label>
              <input type="checkbox" name="enabled" checked={source.enabled} /> On
            </label>
            <label>
              <span class="visually-hidden">Who sees new documents</span>
              <select name="visibility" value={source.visibility}>
                {#each options(WHO) as choice (choice.value)}
                  <option value={choice.value}>{choice.label}</option>
                {/each}
              </select>
            </label>
            <button class="chip">Save</button>
          </form>
          <form method="POST" action="?/scan">
            <input type="hidden" name="id" value={source.id} />
            <button class="chip">Read now</button>
          </form>
        </li>
      {:else}
        <li class="panel stack">No folders or mailboxes yet.</li>
      {/each}
    </ul>

    <form method="POST" action="?/add" class="panel stack narrow">
      <h2>Add a folder</h2>
      <label>Name <input name="name" required maxlength="100" /></label>
      <label>
        Kind
        <select name="kind">
          <option value="library">{KIND.library}</option>
          <option value="scanner">{KIND.scanner}</option>
        </select>
      </label>
      <label>Folder <input name="root" required placeholder="/libraries/documents" /></label>
      <label>
        Who sees the documents
        <select name="visibility">
          {#each options(WHO) as choice (choice.value)}
            <option value={choice.value}>{choice.label}</option>
          {/each}
        </select>
      </label>
      <button class="chip primary">Add</button>
    </form>
  {/if}
</Page>

<style>
  h2 {
    margin: 0;
    font-size: 1.1rem;
  }
</style>
