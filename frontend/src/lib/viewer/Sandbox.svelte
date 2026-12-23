<script lang="ts">
  import { sandboxDocument } from './sandbox';

  let { html, title }: { html: string; title: string } = $props();
</script>

<iframe {title} sandbox="" srcdoc={sandboxDocument(html)}></iframe>

<style>
  iframe {
    width: 100%;
    height: 70vh;
    background: white;
    border: 1px solid var(--edge);
    border-radius: 0.75rem;
  }
</style>
