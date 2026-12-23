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

<ol aria-label="Pages">
  {#each pages as page (page.page_no)}
    <li>
      <button
        aria-current={page.page_no === current ? 'page' : undefined}
        onclick={() => onpick(page.page_no)}
      >
        <img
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
  ol {
    display: flex;
    flex-direction: column;
    gap: 0.5rem;
    max-height: 80vh;
    margin: 0;
    padding: 0;
    overflow-y: auto;
    list-style: none;
  }

  /* The browser skips the pages that are scrolled away. */
  li {
    content-visibility: auto;
    contain-intrinsic-size: auto 9rem;
  }

  button {
    width: 100%;
    padding: 0.3rem;
    background: none;
    border: 2px solid transparent;
    border-radius: 0.5rem;
    color: var(--soft);
    font: inherit;
    cursor: pointer;
  }

  button[aria-current] {
    border-color: var(--accent);
  }

  img {
    display: block;
    width: 100%;
    background: white;
  }
</style>
