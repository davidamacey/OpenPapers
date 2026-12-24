<script lang="ts">
  import type { DocumentCard, DocumentList } from '#lib/api/types.ts';
  import Page from '#lib/components/Page.svelte';
  import EmptyState from '#lib/components/ui/EmptyState.svelte';
  import Icon from '#lib/components/ui/Icon.svelte';
  import LoadMore from '#lib/library/LoadMore.svelte';
  import { trashNotice } from '#lib/words.ts';

  let { data, form } = $props();
</script>

<Page
  title="Trash"
  description={trashNotice(data.originals)}
  problem={data.problem ?? form?.problem}
>
  <LoadMore
    first={data.data?.items ?? []}
    cursor={data.data?.next_cursor ?? null}
    url="/v1/documents?scope=trash"
    items={(answer: DocumentList) => answer.items}
  >
    {#snippet list(shown: DocumentCard[])}
      {#if shown.length}
        <ul class="surface divide-y divide-line">
          {#each shown as document (document.id)}
            <li class="flex items-center gap-3 p-3">
              <span class="min-w-0 flex-1 font-medium break-words">{document.title}</span>
              <form method="POST" action="?/restore">
                <input type="hidden" name="id" value={document.id} />
                <button class="btn-sm"><Icon name="undo-2" size={14} /> Restore</button>
              </form>
            </li>
          {/each}
        </ul>
      {:else}
        <EmptyState icon="trash-2" title="The trash is empty" />
      {/if}
    {/snippet}
  </LoadMore>
</Page>
