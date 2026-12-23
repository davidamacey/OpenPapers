<!-- Provenance: adapted from OpenSuite's lib/components/portal/Thumb.svelte (commit 4752f1a). -->
<script lang="ts">
  import Icon from '#lib/components/ui/Icon.svelte';

  // No address until the page image exists: asking earlier answers 404 in the console.
  let { src }: { src: string | null } = $props();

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

<span
  class="grid h-21 w-16 shrink-0 place-items-center overflow-hidden rounded-control border border-line-strong bg-surface-2 text-fg-3"
>
  {#if broken || !src}
    <Icon name="file-text" size={24} />
  {:else}
    <img class="size-full object-cover object-top" {src} alt="" loading="lazy" {@attach watch} />
  {/if}
</span>
