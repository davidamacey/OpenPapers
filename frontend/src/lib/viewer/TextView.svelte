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
  <p class="notice panel">Loading</p>
{:then { text, html }}
  {#if html === null}
    <pre class="panel">{text}</pre>
  {:else}
    <Sandbox {html} title={filename} />
  {/if}
{:catch}
  <p class="notice panel problem" role="alert">The text did not load.</p>
{/await}

<style>
  pre {
    margin: 0;
    padding: 1rem;
    overflow: auto;
    white-space: pre-wrap;
    overflow-wrap: anywhere;
  }
</style>
