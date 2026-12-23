<script lang="ts">
  import { resolve } from '$app/paths';
  import type { Duplicate } from '#lib/api/types.ts';
  import Page from '#lib/components/Page.svelte';
  import { dayOf } from '#lib/words.ts';

  let { data, form } = $props();

  const HEADINGS: Record<Duplicate['kind'], string> = {
    version: 'Looks like a newer version of',
    duplicate: 'Looks like a copy of',
    related: 'Looks related to'
  };
</script>

{#snippet link(side: Duplicate['older'])}
  <a href={resolve('/d/[id]', { id: side.id })}>{side.title}</a>
  <span class="soft">({dayOf(side.doc_date ?? side.added_at)})</span>
{/snippet}

<Page title="Duplicates" problem={data.problem ?? form?.problem}>
  <ul class="grid">
    {#each data.data?.items ?? [] as pair (pair.id)}
      <li class="panel stack">
        <p>{@render link(pair.newer)}</p>
        <p class="soft">{HEADINGS[pair.kind]}</p>
        <p>{@render link(pair.older)}</p>
        {#if pair.can_resolve}
          <div class="row">
            {#if pair.kind !== 'related'}
              <form method="POST" action="?/version">
                <input type="hidden" name="id" value={pair.id} />
                <button class="chip primary">Make it a version</button>
              </form>
            {/if}
            <form method="POST" action="?/dismiss">
              <input type="hidden" name="id" value={pair.id} />
              <button class="chip">Keep both</button>
            </form>
          </div>
        {/if}
      </li>
    {:else}
      <li class="panel stack">No documents look alike.</li>
    {/each}
  </ul>
  {#if data.data?.next_cursor}
    <p class="row">
      <a
        class="chip"
        href="{resolve('/duplicates')}?cursor={encodeURIComponent(data.data.next_cursor)}"
      >
        Older
      </a>
    </p>
  {/if}
</Page>

<style>
  p {
    margin: 0;
    overflow-wrap: anywhere;
  }

  a {
    color: var(--accent);
  }
</style>
