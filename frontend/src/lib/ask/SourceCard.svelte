<script lang="ts">
  import { resolve } from '$app/paths';
  import type { AskSource } from '#lib/api/types.ts';
  import { anchorQuery } from '#lib/viewer/anchor.ts';
  import PageCrop from '#lib/viewer/PageCrop.svelte';

  let { source }: { source: AskSource } = $props();
</script>

<article class="panel">
  <PageCrop
    src="/v1/documents/{source.document}/pages/{source.page}/image?size=page"
    boxes={source.boxes}
  />
  <a class="chip" href="{resolve('/d/[id]', { id: source.document })}{anchorQuery(source)}">
    [{source.n}] {source.title}, p. {source.page}
  </a>
  <p class="soft">{source.snippet}</p>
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

  .chip {
    padding-block: 0.4rem;
    border-radius: 1rem;
  }

  p {
    margin: 0;
  }
</style>
