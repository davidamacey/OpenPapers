<script lang="ts">
  let { src }: { src: string } = $props();

  const text = $derived(
    fetch(src).then((answer) => {
      if (!answer.ok) throw new Error();
      return answer.text();
    })
  );
</script>

{#await text}
  <p class="notice panel">Loading</p>
{:then content}
  <pre class="panel">{content}</pre>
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
