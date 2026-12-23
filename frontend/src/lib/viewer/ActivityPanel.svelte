<!-- Who did what to the document, newest first. -->
<script lang="ts">
  import type { Activity, ActivityList } from '#lib/api/types.ts';
  import LoadMore from '#lib/library/LoadMore.svelte';
  import { activityOf, momentOf } from '#lib/words.ts';

  let { id, first }: { id: string; first: ActivityList | null } = $props();
</script>

<LoadMore
  first={first?.items ?? []}
  cursor={first?.next_cursor ?? null}
  url="/v1/documents/{id}/activity"
  items={(answer: ActivityList) => answer.items}
>
  {#snippet list(shown: Activity[])}
    <ol>
      {#each shown as entry, n (n)}
        <li>
          <span>{activityOf(entry)}</span>
          <time class="soft" datetime={entry.at}>{momentOf(entry.at)}</time>
        </li>
      {:else}
        <li class="soft">Nothing yet.</li>
      {/each}
    </ol>
  {/snippet}
</LoadMore>

<style>
  ol {
    padding: 0;
    list-style: none;
  }

  li {
    display: flex;
    flex-direction: column;
    padding-block: 0.35rem;
    overflow-wrap: anywhere;
  }
</style>
