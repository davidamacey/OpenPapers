<!-- Provenance: the card is OpenAudio's frontend/src/lib/components/library/RecordingCard.svelte. -->
<script lang="ts">
  import { resolve } from '$app/paths';
  import type { DocumentCard } from '#lib/api/types.ts';
  import { dayOf, KIND, STATE, VISIBILITY } from '#lib/words.ts';
  import Thumb from './Thumb.svelte';

  let { document }: { document: DocumentCard } = $props();
</script>

<article class="surface flex h-full gap-3 p-3 hover:border-line-strong">
  <a href={resolve('/d/[id]', { id: document.id })} tabindex="-1" aria-hidden="true">
    <Thumb
      src={document.state === 'ready'
        ? `/v1/documents/${document.id}/pages/1/image?size=thumb`
        : null}
    />
  </a>
  <div class="flex min-w-0 flex-1 flex-col gap-1.5">
    <h2 class="text-title font-semibold">
      <a
        class="line-clamp-2 break-words hover:text-accent"
        href={resolve('/d/[id]', { id: document.id })}
        title={document.title}
      >
        {document.title}
      </a>
    </h2>
    <p class="text-meta text-fg-3">
      {dayOf(document.doc_date ?? document.added_at)}
      · {KIND[document.kind]}
      {#if document.page_count}· {document.page_count} p.{/if}
    </p>
    <div class="mt-auto flex flex-wrap gap-1.5">
      {#if document.state === 'processing' || document.state === 'new'}
        <span class="chip chip-warn">{STATE[document.state]}</span>
      {:else if document.state === 'failed'}
        <span class="chip chip-danger">{STATE[document.state]}</span>
      {/if}
      <span class="chip">{VISIBILITY[document.visibility]}</span>
      {#if !document.mine}<span class="chip chip-accent">{document.owner.name}</span>{/if}
    </div>
  </div>
</article>
