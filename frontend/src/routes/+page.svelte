<script lang="ts">
  import type { DocumentCard, DocumentPage } from '#lib/api/types.ts';
  import Page from '#lib/components/Page.svelte';
  import Chips from '#lib/library/Chips.svelte';
  import Card from '#lib/library/DocumentCard.svelte';
  import LoadMore from '#lib/library/LoadMore.svelte';
  import { apiParams } from '#lib/library/query.ts';
  import QueryBar from '#lib/search/QueryBar.svelte';

  let { data } = $props();

  const facets = $derived(data.data?.facets);
</script>

<Page title="Library" problem={data.problem}>
  <QueryBar mode="search" filters={data.filters} />

  {#if data.data && facets}
    <Chips
      path="/"
      filters={data.filters}
      groups={[
        { name: 'scope', label: 'Whose', options: facets.scopes },
        { name: 'tag', label: 'Tags', options: facets.tags },
        { name: 'year', label: 'Years', options: facets.years },
        { name: 'kind', label: 'Types', options: facets.kinds }
      ]}
    />
    <LoadMore
      first={data.data.items}
      cursor={data.data.next_cursor}
      url="/v1/documents?{apiParams(data.filters)}"
      items={(answer: DocumentPage) => answer.items}
    >
      {#snippet list(items: DocumentCard[])}
        {#if items.length}
          <ul class="grid">
            {#each items as document (document.id)}
              <li><Card {document} /></li>
            {/each}
          </ul>
        {:else}
          <p class="notice panel">No documents here yet. Drop a file anywhere to add one.</p>
        {/if}
      {/snippet}
    </LoadMore>
  {/if}
</Page>
