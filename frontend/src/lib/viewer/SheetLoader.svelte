<!-- The grid of a spreadsheet, fetched when it is shown: it can be too large for the page's data. -->
<script lang="ts">
  import type { SheetGrid } from './sheet';
  import SheetView from './SheetView.svelte';

  let { src }: { src: string } = $props();

  const content = $derived(
    fetch(src).then(async (answer) => {
      if (!answer.ok) throw new Error();
      return (await answer.json()) as SheetGrid;
    })
  );
</script>

{#await content}
  <p class="text-body text-fg-3" role="status">Loading</p>
{:then grid}
  <SheetView {grid} />
{:catch}
  <p class="text-body text-danger-text" role="alert">
    The spreadsheet did not load. PDF shows its pages.
  </p>
{/await}
