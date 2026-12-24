<!-- "Load more" under a list paged by cursor: the pages after the first are added in place. -->
<script lang="ts" generics="Item">
  import type { Snippet } from 'svelte';
  import { announce } from '#lib/announce.svelte.ts';

  let {
    first,
    cursor,
    url,
    items: itemsOf,
    list
  }: {
    first: Item[];
    cursor: string | null;
    url: string;
    items: (answer: never) => Item[];
    list: Snippet<[Item[]]>;
  } = $props();

  // A new first page (another filter) drops what was added under the old one.
  let added = $derived.by<Item[]>(() => (void first, []));
  let next = $derived(cursor);
  let busy = $state(false);
  let failed = $state(false);

  async function more(): Promise<void> {
    if (!next) return;
    busy = true;
    failed = false;
    const asked = first;
    try {
      const joiner = url.includes('?') ? '&' : '?';
      const answer = await fetch(`${url}${joiner}cursor=${encodeURIComponent(next)}`);
      if (!answer.ok) throw new Error();
      const body = (await answer.json()) as { next_cursor: string | null };
      // A newer list owns the page.
      if (asked !== first) return;
      const fresh = itemsOf(body as never);
      added = [...added, ...fresh];
      announce(`${fresh.length} more shown`);
      next = body.next_cursor;
    } catch {
      failed = true;
    } finally {
      busy = false;
    }
  }
</script>

{@render list([...first, ...added])}

{#if failed}
  <p class="mt-4 text-body text-danger-text" role="alert">The next page did not load.</p>
{/if}
{#if next}
  <div class="mt-4 text-center">
    <button type="button" class="btn" onclick={more} disabled={busy}>
      {busy ? 'Loading' : 'Load more'}
    </button>
  </div>
{/if}
