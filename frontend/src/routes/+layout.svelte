<script lang="ts">
  import Files from '@lucide/svelte/icons/files';
  import '@fontsource/inter/latin-400.css';
  import '@fontsource/inter/latin-500.css';
  import '@fontsource/inter/latin-600.css';
  import '@fontsource/inter/latin-700.css';
  import { onMount } from 'svelte';
  import { resolve } from '$app/paths';
  import Backdrop from '#lib/components/Backdrop.svelte';
  import { periodOf, type Period } from '#lib/words.ts';
  import '../app.css';

  let { children } = $props();

  // The clock is the visitor's: it is only read in the browser.
  let period = $state<Period | null>(null);

  onMount(() => {
    const read = () => (period = periodOf(new Date()));
    read();
    const clock = setInterval(read, 60_000);
    return () => clearInterval(clock);
  });
</script>

<Backdrop {period} />

<header>
  <a class="brand" href={resolve('/')}>
    <Files size={20} aria-hidden="true" />
    OpenPapers
  </a>
</header>

{@render children()}

<style>
  header {
    max-width: 75rem;
    margin: 0 auto;
    padding: 1rem 1rem 0;
  }

  .brand {
    display: inline-flex;
    align-items: center;
    gap: 0.5rem;
    min-height: 2.75rem;
    padding: 0 1rem;
    background: var(--glass-strong);
    border: 1px solid var(--edge);
    border-radius: 999px;
    backdrop-filter: blur(16px);
    color: var(--text);
    font-weight: 600;
    text-decoration: none;
  }
</style>
