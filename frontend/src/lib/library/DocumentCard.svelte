<script lang="ts">
  import { resolve } from '$app/paths';
  import type { DocumentCard } from '#lib/api/types.ts';
  import { dayOf, STATE, VISIBILITY } from '#lib/words.ts';
  import Thumb from './Thumb.svelte';

  let { document }: { document: DocumentCard } = $props();
</script>

<a class="card panel" href={resolve('/d/[id]', { id: document.id })}>
  <Thumb src="/v1/documents/{document.id}/pages/1/image?size=thumb" />
  <span class="text">
    <strong>{document.title}</strong>
    <span class="soft">
      {dayOf(document.doc_date ?? document.added_at)}
      {#if document.page_count}· {document.page_count} p.{/if}
    </span>
    <span class="badges">
      {#if !document.mine}<span>{document.owner.name}</span>{/if}
      <span>{VISIBILITY[document.visibility]}</span>
      {#if document.state !== 'ready'}<span class={document.state}>
          {STATE[document.state]}
        </span>{/if}
    </span>
  </span>
</a>

<style>
  .card {
    display: flex;
    gap: 0.85rem;
    height: 100%;
    padding: 0.85rem;
    color: var(--text);
    text-decoration: none;
  }

  .text {
    display: flex;
    flex-direction: column;
    gap: 0.25rem;
    min-width: 0;
    overflow-wrap: anywhere;
  }

  .badges {
    display: flex;
    flex-wrap: wrap;
    gap: 0.35rem;
    font-size: 0.8rem;
  }

  .badges span {
    padding: 0 0.6rem;
    border: 1px solid var(--edge);
    border-radius: 999px;
  }

  .badges .processing {
    color: var(--slow);
  }

  .badges .failed {
    color: var(--down);
  }
</style>
