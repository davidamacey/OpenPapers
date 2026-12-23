<!-- Provenance: adapted from OpenSuite's lib/components/portal/Thumb.svelte (commit 4752f1a). -->
<script lang="ts">
  import FileText from '@lucide/svelte/icons/file-text';

  let { src }: { src: string } = $props();

  let broken = $state(false);

  // Listened for in script: an `onerror` attribute would render as an inline handler, which the
  // content security policy blocks. The image may also have failed before the script arrived.
  function watch(image: HTMLImageElement) {
    const fail = () => (broken = true);
    if (image.complete && !image.naturalWidth) fail();
    image.addEventListener('error', fail);
    return () => image.removeEventListener('error', fail);
  }
</script>

<span class="thumb">
  {#if broken}
    <FileText size={28} strokeWidth={1.5} aria-hidden="true" />
  {:else}
    <img {src} alt="" loading="lazy" {@attach watch} />
  {/if}
</span>

<style>
  .thumb {
    display: grid;
    flex: none;
    place-items: center;
    width: 5rem;
    height: 6.5rem;
    overflow: hidden;
    border: 1px solid var(--edge);
    border-radius: 0.75rem;
    background: rgb(255 255 255 / 7%);
    color: var(--docs);
  }

  img {
    width: 100%;
    height: 100%;
    object-fit: cover;
    object-position: top;
  }
</style>
