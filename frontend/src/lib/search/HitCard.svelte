<script lang="ts">
  import { resolve } from '$app/paths';
  import type { SearchHit } from '#lib/api/types.ts';
  import { markedSegments } from '#lib/library/marks.ts';
  import { anchorQuery } from '#lib/viewer/anchor.ts';
  import PageCrop from '#lib/viewer/PageCrop.svelte';
  import { dayOf } from '#lib/words.ts';

  let { hit }: { hit: SearchHit } = $props();

  const query = $derived(anchorQuery(hit));
  const id = $derived(hit.document.id);
</script>

<article class="panel">
  <PageCrop
    src="/v1/documents/{hit.document.id}/pages/{hit.page}/image?size=page"
    boxes={hit.boxes}
  />
  <h2><a href="{resolve('/d/[id]', { id })}{query}">{hit.document.title}</a></h2>
  <p class="soft">p. {hit.page} {dayOf(hit.document.date)}</p>
  <p>
    {#each markedSegments(hit.snippet, hit.marks) as segment, index (index)}
      {#if segment.marked}<mark>{segment.text}</mark>{:else}{segment.text}{/if}
    {/each}
  </p>
  <div class="row">
    {#each hit.reasons as reason (reason)}<span class="reason">{reason}</span>{/each}
    <a class="chip" href="{resolve('/d/[id]', { id })}{query}">Open at page {hit.page}</a>
  </div>
</article>

<style>
  article {
    display: flex;
    flex-direction: column;
    gap: 0.5rem;
    height: 100%;
    padding: 1rem;
    overflow-wrap: anywhere;
  }

  h2 {
    margin: 0;
    font-size: 1.05rem;
  }

  h2 a {
    color: var(--text);
  }

  p {
    margin: 0;
  }

  mark {
    background: var(--accent);
    color: var(--on-accent);
    border-radius: 0.2rem;
  }

  .reason {
    padding: 0 0.6rem;
    border: 1px solid var(--edge);
    border-radius: 999px;
    font-size: 0.8rem;
  }
</style>
