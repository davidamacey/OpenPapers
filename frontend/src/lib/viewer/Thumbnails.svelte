<script lang="ts">
  import type { PageInfo } from '#lib/api/types.ts';

  let {
    pages,
    current,
    imageUrl,
    onpick
  }: {
    pages: PageInfo[];
    current: number;
    imageUrl: (page: number) => string;
    onpick: (page: number) => void;
  } = $props();
</script>

<ol class="flex max-h-[75vh] flex-col gap-2 overflow-y-auto pr-1" aria-label="Pages">
  {#each pages as page (page.page_no)}
    <li class="thumb">
      <button
        type="button"
        class="w-full rounded-control border-2 p-1 text-meta text-fg-3 tabular-nums {page.page_no ===
        current
          ? 'border-accent text-accent-text'
          : 'border-transparent hover:border-line-strong'}"
        aria-current={page.page_no === current ? 'page' : undefined}
        onclick={() => onpick(page.page_no)}
      >
        <img
          class="block w-full bg-paper"
          src={imageUrl(page.page_no)}
          alt="Page {page.page_no}"
          loading="lazy"
          style="aspect-ratio:{page.width_pt / page.height_pt}"
        />
        {page.page_no}
      </button>
    </li>
  {/each}
</ol>

<style>
  /* The browser skips the pages that are scrolled away. */
  .thumb {
    content-visibility: auto;
    contain-intrinsic-size: auto 9rem;
  }
</style>
