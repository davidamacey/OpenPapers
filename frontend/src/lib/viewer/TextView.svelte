<script lang="ts">
  import { renderText } from './render';
  import Sandbox from './Sandbox.svelte';

  let { src, filename }: { src: string; filename: string } = $props();

  const content = $derived(
    fetch(src).then(async (answer) => {
      if (!answer.ok) throw new Error();
      const text = await answer.text();
      return { text, html: await renderText(text, filename) };
    })
  );
</script>

{#await content}
  <p class="text-body text-fg-3" role="status">Loading</p>
{:then { text, html }}
  {#if html === null}
    <pre
      class="max-h-[75vh] overflow-auto rounded-control bg-surface-2 p-3 text-meta break-words whitespace-pre-wrap">{text}</pre>
  {:else}
    <Sandbox {html} title={filename} />
  {/if}
{:catch}
  <p class="text-body text-danger-text" role="alert">The text did not load.</p>
{/await}
