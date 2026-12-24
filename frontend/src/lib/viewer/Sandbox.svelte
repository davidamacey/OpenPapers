<script lang="ts">
  import { sandboxDocument } from './sandbox';

  let { html, title }: { html: string; title: string } = $props();
</script>

<iframe {title} sandbox="" srcdoc={sandboxDocument(html)}></iframe>

<style>
  iframe {
    width: 100%;
    height: 70vh;
    background: var(--color-paper);
    border: 1px solid var(--color-line-strong);
    border-radius: var(--radius-control);
  }
</style>
