<script lang="ts">
  import { resolve } from '$app/paths';
  import Page from '#lib/components/Page.svelte';
  import ActivityPanel from '#lib/viewer/ActivityPanel.svelte';
  import { anchorBoxes } from '#lib/viewer/anchor.ts';
  import DetailsPanel from '#lib/viewer/DetailsPanel.svelte';
  import DocumentViewer from '#lib/viewer/DocumentViewer.svelte';
  import ProcessingPanel from '#lib/viewer/ProcessingPanel.svelte';
  import SharePanel from '#lib/viewer/SharePanel.svelte';

  let { data, form } = $props();

  type Tab = 'details' | 'share' | 'ask' | 'activity' | 'processing';
  const tabs = $derived<[Tab, string][]>([
    ['details', 'Details'],
    ...(data.shares ? [['share', 'Share'] as [Tab, string]] : []),
    ['ask', 'Ask this document'],
    ...(data.document.can_manage ? [['activity', 'Activity'] as [Tab, string]] : []),
    ['processing', 'Processing']
  ]);
  // A new link is shown once, after the page has loaded again: its tab is the one to show.
  let open = $derived<Tab | null>(form && 'link' in form ? 'share' : 'details');
  const boxes = $derived(anchorBoxes(data.anchor, data.chunk));

  function keys(event: KeyboardEvent): void {
    if (event.key === 'Escape') open = null;
    else if (event.key === '/' && !(event.target as HTMLElement).closest('input, textarea')) {
      event.preventDefault();
      location.assign(resolve('/search'));
    }
  }
</script>

<svelte:window onkeydown={keys} />

<Page title={data.document.title} problem={form && 'problem' in form ? form.problem : null}>
  <div class={['layout', { closed: !open }]}>
    <section aria-label="Document">
      <DocumentViewer
        document={data.document}
        pageList={data.pages}
        email={data.email}
        start={data.anchor.page}
        {boxes}
      />
    </section>

    <aside class="panel">
      <div class="row">
        {#each tabs as [tab, name] (tab)}
          <button class="chip" aria-pressed={open === tab} onclick={() => (open = tab)}>
            {name}
          </button>
        {/each}
      </div>
      {#if open === 'details'}
        <DetailsPanel
          document={data.document}
          versions={data.versions}
          tags={data.tags}
          allTags={data.allTags}
        />
      {:else if open === 'share' && data.shares}
        <SharePanel
          shares={data.shares}
          canLink={data.document.can_manage && data.me?.role !== 'child'}
          link={form && 'link' in form ? (form.link ?? null) : null}
        />
      {:else if open === 'ask'}
        <form action={resolve('/ask')} class="stack">
          <label for="question">Question about this document</label>
          <input id="question" name="q" required />
          <input type="hidden" name="document" value={data.document.id} />
          <button class="chip primary">Ask</button>
        </form>
      {:else if open === 'activity'}
        <ActivityPanel id={data.document.id} first={data.activity} />
      {:else if open === 'processing'}
        <ProcessingPanel id={data.document.id} canRun={data.document.can_edit} />
      {/if}
    </aside>
  </div>
</Page>

<style>
  .layout {
    display: grid;
    gap: 1rem;
  }

  section {
    min-width: 0;
  }

  aside {
    align-self: start;
    min-width: 0;
    padding: 1rem;
  }

  @media (min-width: 900px) {
    .layout {
      grid-template-columns: minmax(0, 1fr) 22rem;
    }

    .layout.closed {
      grid-template-columns: minmax(0, 1fr) auto;
    }
  }
</style>
