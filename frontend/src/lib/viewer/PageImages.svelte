<!-- Continuous pages from the server's page images: what a guest sees, who may not have the file. -->
<script lang="ts">
  import type { PageInfo } from '#lib/api/types.ts';
  import type { Box, Rotation } from './boxes';
  import PageSheet from './PageSheet.svelte';

  let {
    pages,
    imageUrl,
    start = 1,
    zoom = 1,
    rotation = 0,
    boxes = new Map()
  }: {
    pages: PageInfo[];
    imageUrl: (page: number) => string;
    start?: number;
    zoom?: number;
    rotation?: Rotation;
    boxes?: Map<number, Box[]>;
  } = $props();

  function arrive(n: number) {
    return (element: HTMLElement) => {
      if (n === start && n > 1) element.scrollIntoView();
    };
  }
</script>

<ol style="width:{zoom * 100}%">
  {#each pages as page (page.n)}
    <li id="page-{page.n}" data-page={page.n} {@attach arrive(page.n)}>
      <PageSheet
        src={imageUrl(page.n)}
        label="Page {page.n}"
        widthPt={page.width_pt}
        heightPt={page.height_pt}
        boxes={boxes.get(page.n)}
        {rotation}
      />
    </li>
  {/each}
</ol>

<style>
  ol {
    display: flex;
    flex-direction: column;
    gap: 0.75rem;
    margin: 0 auto;
    padding: 0;
    list-style: none;
  }
</style>
