<script lang="ts">
  import { resolve } from '$app/paths';
  import type { DocumentCard, DocumentList } from '#lib/api/types.ts';
  import Page from '#lib/components/Page.svelte';
  import EmptyState from '#lib/components/ui/EmptyState.svelte';
  import Icon from '#lib/components/ui/Icon.svelte';
  import Chips from '#lib/library/Chips.svelte';
  import Card from '#lib/library/DocumentCard.svelte';
  import LoadMore from '#lib/library/LoadMore.svelte';
  import { apiParams } from '#lib/library/query.ts';
  import QueryBar from '#lib/search/QueryBar.svelte';
  import { KIND, options, SCOPE } from '#lib/words.ts';

  let { data } = $props();
</script>

<Page
  title="Library"
  description="The household's documents. Drop a file anywhere to add one."
  problem={data.problem}
>
  {#snippet actions()}
    <a class="btn btn-primary" href={resolve('/upload')}><Icon name="upload" /> Upload</a>
  {/snippet}

  <QueryBar mode="search" filters={data.filters} switcher={false} />

  {#if data.data}
    <Chips
      path="/"
      filters={data.filters}
      groups={[
        { name: 'scope', label: 'Whose', options: options(SCOPE) },
        {
          name: 'tag',
          label: 'Tags',
          options: data.tags.map((tag) => ({ value: tag.name, label: tag.name }))
        },
        {
          name: 'year',
          label: 'Years',
          options: data.years.map((year) => ({ value: String(year), label: String(year) }))
        },
        { name: 'kind', label: 'Types', options: options(KIND) }
      ]}
    />
    <LoadMore
      first={data.data.items}
      cursor={data.data.next_cursor}
      url="/v1/documents?{apiParams(data.filters)}"
      items={(answer: DocumentList) => answer.items}
    >
      {#snippet list(items: DocumentCard[])}
        {#if items.length}
          <ul class="card-grid">
            {#each items as document (document.id)}
              <li><Card {document} /></li>
            {/each}
          </ul>
        {:else}
          <EmptyState
            icon="file-text"
            title="No documents here yet"
            description="Drop a file anywhere to add one, or change the filters."
          />
        {/if}
      {/snippet}
    </LoadMore>
  {/if}
</Page>
