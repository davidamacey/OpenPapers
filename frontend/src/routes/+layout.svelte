<script lang="ts">
  import Files from '@lucide/svelte/icons/files';
  import '@fontsource/inter/latin-400.css';
  import '@fontsource/inter/latin-500.css';
  import '@fontsource/inter/latin-600.css';
  import '@fontsource/inter/latin-700.css';
  import { onMount } from 'svelte';
  import { goto } from '$app/navigation';
  import { resolve } from '$app/paths';
  import { page } from '$app/state';
  import Backdrop from '#lib/components/Backdrop.svelte';
  import { pending } from '#lib/library/pending.svelte.ts';
  import { periodOf, type Period } from '#lib/words.ts';
  import '../app.css';

  let { data, children } = $props();

  const links = [
    { path: '/upload', name: 'Upload' },
    { path: '/search', name: 'Search' },
    { path: '/ask', name: 'Ask' },
    { path: '/shared', name: 'Shared' },
    { path: '/duplicates', name: 'Duplicates' },
    { path: '/trash', name: 'Trash' },
    { path: '/status', name: 'Status' },
    { path: '/settings', name: 'Settings' }
  ] as const;

  // The clock is the visitor's: it is only read in the browser.
  let period = $state<Period | null>(null);

  onMount(() => {
    const read = () => (period = periodOf(new Date()));
    read();
    const clock = setInterval(read, 60_000);
    return () => clearInterval(clock);
  });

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

<Backdrop {period} />

{#if !data.guest}
  <nav aria-label="OpenPapers">
    <a class="chip brand" href={resolve('/')}>
      <Files size={20} aria-hidden="true" />
      OpenPapers
    </a>
    {#if data.me}
      {#each links as link (link.path)}
        <a
          class="chip"
          href={resolve(link.path)}
          aria-current={page.url.pathname === link.path ? 'page' : undefined}
        >
          {link.name}
        </a>
      {/each}
      <form method="POST" action="/signin?/signout">
        <button class="chip">Sign out</button>
      </form>
    {/if}
  </nav>
{/if}

{@render children()}

<style>
  nav {
    display: flex;
    flex-wrap: wrap;
    justify-content: center;
    gap: 0.5rem;
    max-width: 75rem;
    margin: 0 auto;
    padding: 1rem 1rem 0;
  }

  /* One scrolling row on a phone, with targets still 44 px high. */
  @media (max-width: 599.98px) {
    nav {
      flex-wrap: nowrap;
      justify-content: flex-start;
      overflow-x: auto;
    }
  }
</style>
