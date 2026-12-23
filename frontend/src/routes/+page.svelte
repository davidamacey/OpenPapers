<svelte:head>
  <title>Library · OpenPapers</title>
</svelte:head>

<main>
  <h1>Library</h1>
  <section class="empty">
    <p>No documents yet.</p>
    <p class="soft">Uploading is not built yet.</p>
  </section>
</main>

<style>
  main {
    max-width: 75rem;
    margin: 0 auto;
    padding: 0 1rem 4rem;
  }

  h1 {
    width: fit-content;
    margin: 1.25rem auto 1.5rem;
    padding: 0.2rem 1.25rem;
    background: var(--glass);
    border-radius: 999px;
    backdrop-filter: blur(14px);
    font-size: clamp(2rem, 6vw, 2.75rem);
    line-height: 1.1;
    letter-spacing: -0.02em;
  }

  .empty {
    max-width: 30rem;
    margin: 0 auto;
    padding: 2rem 1.5rem;
    background: var(--glass-strong);
    border: 1px solid var(--edge);
    border-radius: 1.25rem;
    backdrop-filter: blur(16px);
    text-align: center;
  }

  .soft {
    color: var(--soft);
  }
</style>
