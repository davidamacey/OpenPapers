<!-- One numbered source of an answer: the region it came from, and a link to that place. -->
<script lang="ts">
  import { resolve } from '$app/paths';
  import type { AskSource } from '#lib/api/types.ts';
  import { anchorQuery } from '#lib/viewer/anchor.ts';
  import PageCrop from '#lib/viewer/PageCrop.svelte';

  let { source }: { source: AskSource } = $props();
</script>

<article class="surface flex h-full flex-col gap-2 p-3">
  <PageCrop
    src="/v1/documents/{source.document.id}/pages/{source.page}/image?size=page"
    boxes={source.boxes}
  />
  <a
    class="flex items-start gap-2 text-body break-words hover:text-accent"
    href="{resolve('/d/[id]', { id: source.document.id })}{anchorQuery(source)}"
  >
    <span class="chip chip-accent">{source.n}</span>
    <span>{source.document.title}, p. {source.page}</span>
  </a>
</article>
