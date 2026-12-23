<!-- Provenance: the heading is OpenSuite's PortalShell (commit 4752f1a). -->
<script lang="ts">
  import type { Snippet } from 'svelte';

  let {
    title,
    problem = null,
    children
  }: { title: string; problem?: string | null; children: Snippet } = $props();
</script>

<svelte:head>
  <title>{title} · OpenPapers</title>
</svelte:head>

<main>
  <h1>{title}</h1>
  {#if problem}<p class="notice panel problem" role="alert">{problem}</p>{/if}
  {@render children()}
</main>

<style>
  main {
    max-width: 75rem;
    margin: 0 auto;
    padding: 0 1rem 4rem;
  }

  /* A pane of the same glass: the heading stays readable over a moon or a bright star. */
  h1 {
    width: fit-content;
    max-width: 100%;
    margin: 1.25rem auto 1rem;
    padding: 0.2rem 1.25rem;
    background: var(--glass);
    border-radius: 999px;
    backdrop-filter: blur(14px);
    font-size: clamp(1.6rem, 6vw, 2.75rem);
    line-height: 1.15;
    letter-spacing: -0.02em;
    text-align: center;
    overflow-wrap: anywhere;
    text-shadow: 0 1px 12px rgb(0 0 0 / 45%);
  }
</style>
