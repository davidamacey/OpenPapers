<script lang="ts">
  import type { DocumentCard, DocumentList } from '#lib/api/types.ts';
  import Page from '#lib/components/Page.svelte';
  import LoadMore from '#lib/library/LoadMore.svelte';
  import { trashNotice } from '#lib/words.ts';

  let { data, form } = $props();
</script>

<Page title="Trash" problem={data.problem ?? form?.problem}>
  <p class="notice panel">{trashNotice(data.originals)}</p>
  <LoadMore
    first={data.data?.items ?? []}
    cursor={data.data?.next_cursor ?? null}
    url="/v1/documents?scope=trash"
    items={(answer: DocumentList) => answer.items}
  >
    {#snippet list(shown: DocumentCard[])}
      <ul class="grid">
        {#each shown as document (document.id)}
          <li class="panel stack">
            <strong>{document.title}</strong>
            <form method="POST" action="?/restore">
              <input type="hidden" name="id" value={document.id} />
              <button class="chip">Restore</button>
            </form>
          </li>
        {:else}
          <li class="panel stack">The trash is empty.</li>
        {/each}
      </ul>
    {/snippet}
  </LoadMore>
</Page>
