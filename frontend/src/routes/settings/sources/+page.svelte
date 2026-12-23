<script lang="ts">
  import type { Source, Visibility } from '#lib/api/types.ts';
  import { resolve } from '$app/paths';
  import Page from '#lib/components/Page.svelte';
  import EmptyState from '#lib/components/ui/EmptyState.svelte';
  import Icon from '#lib/components/ui/Icon.svelte';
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

<Page
  title="Folders and mail"
  description="Folders and mailboxes the server reads documents from."
  problem={form?.problem ?? data.problem}
>
  {#snippet actions()}
    <a class="btn btn-ghost" href={resolve('/settings')}>Settings</a>
  {/snippet}
  {#if data.data}
    {#if data.data.items.length}
      <ul class="card-grid">
        {#each data.data.items as source (source.id)}
          <li class="surface flex flex-col gap-2 p-3">
            <div class="flex items-start justify-between gap-2">
              <h2 class="min-w-0 text-title font-semibold break-words">{source.name}</h2>
              {#if source.scan_state && source.scan_state !== 'ok'}
                <span
                  class="chip {source.scan_state === 'scanning' ? 'chip-accent' : 'chip-danger'}"
                >
                  {source.scan_state}
                </span>
              {/if}
            </div>
            <p class="text-meta break-words text-fg-3">
              {KIND[source.kind]}
              {#if source.root}<span class="font-mono">{source.root}</span>{/if}
            </p>
            <p class="text-meta text-fg-3">
              {source.last_scan_at ? `Last read ${dayOf(source.last_scan_at)}` : 'Not read yet'}
              {#if source.waiting}, {source.waiting} waiting{/if}
              {#if source.refused}, {source.refused} refused{/if}
            </p>
            <form method="POST" action="?/change" class="flex flex-wrap items-center gap-2">
              <input type="hidden" name="id" value={source.id} />
              <label class="flex min-h-8 items-center gap-2 text-body">
                <input type="checkbox" name="enabled" checked={source.enabled} /> On
              </label>
              <label class="min-w-0 flex-1">
                <span class="sr-only">Who sees new documents</span>
                <select class="select" name="visibility" value={source.visibility}>
                  {#each options(WHO) as choice (choice.value)}
                    <option value={choice.value}>{choice.label}</option>
                  {/each}
                </select>
              </label>
              <button class="btn-sm">Save</button>
            </form>
            <form method="POST" action="?/scan" class="mt-auto">
              <input type="hidden" name="id" value={source.id} />
              <button class="btn-sm"><Icon name="refresh-cw" size={14} /> Read now</button>
            </form>
          </li>
        {/each}
      </ul>
    {:else}
      <EmptyState icon="folder-open" title="No folders or mailboxes yet" />
    {/if}

    <form method="POST" action="?/add" class="surface mt-6 max-w-xl space-y-3 p-4">
      <h2 class="text-title font-semibold">Add a folder</h2>
      <div>
        <label class="label" for="source-name">Name</label>
        <input class="input" id="source-name" name="name" required maxlength="100" />
      </div>
      <div>
        <label class="label" for="source-kind">Kind</label>
        <select class="select" id="source-kind" name="kind">
          <option value="library">{KIND.library}</option>
          <option value="scanner">{KIND.scanner}</option>
        </select>
      </div>
      <div>
        <label class="label" for="source-root">Folder</label>
        <input
          class="input font-mono"
          id="source-root"
          name="root"
          required
          placeholder="/libraries/documents"
        />
      </div>
      <div>
        <label class="label" for="source-visibility">Who sees the documents</label>
        <select class="select" id="source-visibility" name="visibility">
          {#each options(WHO) as choice (choice.value)}
            <option value={choice.value}>{choice.label}</option>
          {/each}
        </select>
      </div>
      <button class="btn btn-primary"><Icon name="plus" /> Add</button>
    </form>
  {/if}
</Page>
