<script lang="ts">
  import { resolve } from '$app/paths';
  import type { Duplicate } from '#lib/api/types.ts';
  import Page from '#lib/components/Page.svelte';
  import EmptyState from '#lib/components/ui/EmptyState.svelte';
  import { dayOf } from '#lib/words.ts';

  let { data, form } = $props();

  const HEADINGS: Record<Duplicate['kind'], string> = {
    version: 'Looks like a newer version of',
    duplicate: 'Looks like a copy of',
    related: 'Looks related to'
  };
</script>

{#snippet link(side: Duplicate['older'])}
  <a class="font-medium break-words hover:text-accent" href={resolve('/d/[id]', { id: side.id })}>
    {side.title}
  </a>
  <span class="text-meta text-fg-3">({dayOf(side.doc_date ?? side.added_at)})</span>
{/snippet}

<Page
  title="Duplicates"
  description="Documents that look alike. Make one a version of the other, or keep both."
  problem={data.problem ?? form?.problem}
>
  {#if data.data?.items.length}
    <ul class="card-grid">
      {#each data.data.items as pair (pair.id)}
        <li class="surface flex flex-col gap-2 p-3 text-body">
          <p>{@render link(pair.newer)}</p>
          <p class="text-meta text-fg-3">{HEADINGS[pair.kind]}</p>
          <p>{@render link(pair.older)}</p>
          {#if pair.can_resolve}
            <div class="mt-auto flex flex-wrap gap-2 pt-1">
              {#if pair.kind !== 'related'}
                <form method="POST" action="?/version">
                  <input type="hidden" name="id" value={pair.id} />
                  <button class="btn-sm btn-primary">Make it a version</button>
                </form>
              {/if}
              <form method="POST" action="?/dismiss">
                <input type="hidden" name="id" value={pair.id} />
                <button class="btn-sm">Keep both</button>
              </form>
            </div>
          {/if}
        </li>
      {/each}
    </ul>
  {:else}
    <EmptyState icon="copy" title="No documents look alike" />
  {/if}
  {#if data.data?.next_cursor}
    <div class="mt-4 text-center">
      <a
        class="btn"
        href="{resolve('/duplicates')}?cursor={encodeURIComponent(data.data.next_cursor)}"
      >
        Older
      </a>
    </div>
  {/if}
</Page>
