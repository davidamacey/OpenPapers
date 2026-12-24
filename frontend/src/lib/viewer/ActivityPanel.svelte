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
    <ol class="divide-y divide-line">
      {#each shown as entry, n (n)}
        <li class="flex flex-col py-1.5 break-words">
          <span class="text-body">{activityOf(entry)}</span>
          <time class="text-meta text-fg-3" datetime={entry.at}>{momentOf(entry.at)}</time>
        </li>
      {:else}
        <li class="text-body text-fg-3">Nothing yet.</li>
      {/each}
    </ol>
  {/snippet}
</LoadMore>
