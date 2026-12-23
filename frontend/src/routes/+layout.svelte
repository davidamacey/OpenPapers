<!-- Provenance: the shell is OpenAudio's frontend/src/routes/+layout.svelte. -->
<script lang="ts">
  import { goto } from '$app/navigation';
  import { resolve } from '$app/paths';
  import Announcer from '#lib/components/Announcer.svelte';
  import AppSidebar from '#lib/components/shell/AppSidebar.svelte';
  import { pending } from '#lib/library/pending.svelte.ts';
  import '../app.css';

  let { data, children } = $props();

  // A file dropped anywhere goes to the upload page.
  const takes = (event: DragEvent) =>
    Boolean(data.me) && Boolean(event.dataTransfer?.types.includes('Files'));

  function over(event: DragEvent): void {
    if (takes(event)) event.preventDefault();
  }

  async function drop(event: DragEvent): Promise<void> {
    if (!takes(event)) return;
    event.preventDefault();
    pending.push(...(event.dataTransfer?.files ?? []));
    await goto(resolve('/upload'));
  }
</script>

<svelte:window ondragover={over} ondrop={drop} />

<a
  href="#main"
  class="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:rounded-control focus:bg-surface-3 focus:px-3 focus:py-2"
>
  Skip to content
</a>
<div class="min-h-dvh md:flex">
  {#if data.me && !data.guest}
    <AppSidebar />
  {/if}
  <div class="min-w-0 flex-1">
    <main id="main" tabindex="-1">
      {@render children()}
    </main>
  </div>
</div>

<Announcer />
