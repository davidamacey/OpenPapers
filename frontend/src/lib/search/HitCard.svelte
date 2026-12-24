<!-- One search hit: the region of the page it was found in, and its words with the matches marked. -->
<script lang="ts">
  import { resolve } from '$app/paths';
  import type { SearchHit } from '#lib/api/types.ts';
  import { markedSegments } from '#lib/library/marks.ts';
  import { anchorQuery } from '#lib/viewer/anchor.ts';
  import PageCrop from '#lib/viewer/PageCrop.svelte';
  import { KIND } from '#lib/words.ts';

  let { hit }: { hit: SearchHit } = $props();

  // Page 0: text of a format with no pages, so nothing to draw and nowhere to jump to.
  const paged = $derived(hit.page > 0);
  const query = $derived(paged ? anchorQuery(hit) : '');
  const id = $derived(hit.document.id);
</script>

<article class="surface flex flex-col gap-3 p-3 sm:flex-row">
  {#if paged}
    <div class="w-full shrink-0 sm:w-56">
      <PageCrop
        src="/v1/documents/{hit.document.id}/pages/{hit.page}/image?size=page"
        boxes={hit.boxes}
      />
    </div>
  {/if}
  <div class="flex min-w-0 flex-1 flex-col gap-1.5">
    <h2 class="text-title font-semibold">
      <a class="break-words hover:text-accent" href="{resolve('/d/[id]', { id })}{query}">
        {hit.document.title}
      </a>
    </h2>
    <p class="text-meta text-fg-3">{paged ? `p. ${hit.page} · ` : ''}{KIND[hit.document.kind]}</p>
    <p class="text-body break-words text-fg-2">
      {#each markedSegments(hit.snippet, hit.marks) as segment, index (index)}
        {#if segment.marked}<mark class="rounded-chip bg-accent-soft px-0.5 text-accent-text">
            {segment.text}
          </mark>{:else}{segment.text}{/if}
      {/each}
    </p>
    <a class="btn-sm mt-auto self-start" href="{resolve('/d/[id]', { id })}{query}">
      {paged ? `Open at page ${hit.page}` : 'Open'}
    </a>
  </div>
</article>
