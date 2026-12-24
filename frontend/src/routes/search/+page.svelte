<script lang="ts">
  import type { SearchHit, SearchOut } from '#lib/api/types.ts';
  import Page from '#lib/components/Page.svelte';
  import EmptyState from '#lib/components/ui/EmptyState.svelte';
  import Chips from '#lib/library/Chips.svelte';
  import LoadMore from '#lib/library/LoadMore.svelte';
  import { apiParams } from '#lib/library/query.ts';
  import HitCard from '#lib/search/HitCard.svelte';
  import QueryBar from '#lib/search/QueryBar.svelte';
  import { KIND } from '#lib/words.ts';

  let { data } = $props();

  const facets = $derived(data.data?.facets);
  // The API names a type by its value (`pdf`); the library's words name it (`PDF`).
  const kinds = $derived(
    facets?.kind.map((option) => ({
      ...option,
      label: KIND[option.value as keyof typeof KIND] ?? option.label
    }))
  );
</script>

<Page
  title="Search"
  description="The words of every page you may read, with the place they are on."
  problem={data.problem}
>
  <QueryBar mode="search" filters={data.filters} />

  {#if data.data && facets}
    <Chips
      path="/search"
      filters={data.filters}
      groups={[
        { name: 'kind', label: 'Types', options: kinds ?? [] },
        { name: 'tag', label: 'Tags', options: facets.tag },
        { name: 'year', label: 'Years', options: facets.year },
        { name: 'owner', label: 'Owners', options: facets.owner }
      ]}
    />
    <LoadMore
      first={data.data.hits}
      cursor={data.data.next_cursor}
      url="/v1/search?{apiParams(data.filters)}"
      items={(answer: SearchOut) => answer.hits}
    >
      {#snippet list(hits: SearchHit[])}
        {#if hits.length}
          <ul class="flex flex-col gap-3">
            {#each hits as hit (`${hit.document.id}:${hit.page}`)}
              <li><HitCard {hit} /></li>
            {/each}
          </ul>
        {:else}
          <EmptyState icon="search" title="Nothing matches" description="Try other words." />
        {/if}
      {/snippet}
    </LoadMore>
  {/if}
</Page>
