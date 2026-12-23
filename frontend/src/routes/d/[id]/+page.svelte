<!-- Provenance: the document beside a tabbed inspector is OpenAudio's WorkbenchView layout. -->
<script lang="ts">
  import { resolve } from '$app/paths';
  import Page from '#lib/components/Page.svelte';
  import Icon from '#lib/components/ui/Icon.svelte';
  import Tabs from '#lib/components/ui/Tabs.svelte';
  import ActivityPanel from '#lib/viewer/ActivityPanel.svelte';
  import { anchorBoxes } from '#lib/viewer/anchor.ts';
  import DetailsPanel from '#lib/viewer/DetailsPanel.svelte';
  import DocumentViewer from '#lib/viewer/DocumentViewer.svelte';
  import ProcessingPanel from '#lib/viewer/ProcessingPanel.svelte';
  import SharePanel from '#lib/viewer/SharePanel.svelte';
  import { dayOf, KIND, STATE, VISIBILITY } from '#lib/words.ts';

  let { data, form } = $props();

  type Tab = 'details' | 'share' | 'ask' | 'activity' | 'processing';
  const tabs = $derived<{ id: Tab; label: string }[]>([
    { id: 'details', label: 'Details' },
    ...(data.shares ? [{ id: 'share' as const, label: 'Share' }] : []),
    { id: 'ask', label: 'Ask' },
    ...(data.document.can_manage ? [{ id: 'activity' as const, label: 'Activity' }] : []),
    { id: 'processing', label: 'Processing' }
  ]);
  // A new link is shown once, after the page has loaded again: its tab is the one to show.
  let open = $derived<Tab | null>(form && 'link' in form ? 'share' : 'details');
  let last = $state<Tab>('details');
  const boxes = $derived(anchorBoxes(data.anchor, data.chunk));
  const document = $derived(data.document);

  function keys(event: KeyboardEvent): void {
    if (event.key === 'Escape') open = null;
    else if (event.key === '/' && !(event.target as HTMLElement).closest('input, textarea')) {
      event.preventDefault();
      location.assign(resolve('/search'));
    }
  }
</script>

<svelte:window onkeydown={keys} />

<Page title={document.title} wide problem={form && 'problem' in form ? form.problem : null}>
  {#snippet actions()}
    <button
      type="button"
      class="btn"
      aria-pressed={open !== null}
      onclick={() => (open = open ? null : last)}
    >
      Side panel
    </button>
  {/snippet}

  <div class="-mt-3 mb-4 flex flex-wrap items-center gap-2 text-meta text-fg-3">
    <a href={resolve('/')} class="btn-sm btn-ghost">Library</a>
    <span class="chip">{KIND[document.kind]}</span>
    {#if document.state !== 'ready'}
      <span class="chip {document.state === 'failed' ? 'chip-danger' : 'chip-warn'}">
        {STATE[document.state]}
      </span>
    {/if}
    <span class="chip">{VISIBILITY[document.visibility]}</span>
    <span>{document.owner.name}</span>
    <span>{dayOf(document.doc_date ?? document.added_at)}</span>
    {#if document.page_count}<span>{document.page_count} p.</span>{/if}
  </div>

  <div class="grid items-start gap-4 {open ? 'lg:grid-cols-[minmax(0,1fr)_24rem]' : ''}">
    <section class="surface min-w-0 p-3" aria-label="Document">
      <DocumentViewer
        {document}
        pageList={data.pages}
        email={data.email}
        start={data.anchor.page}
        {boxes}
      />
    </section>

    {#if open}
      <aside class="surface min-w-0 lg:sticky lg:top-4" aria-label="Inspector">
        <Tabs
          items={tabs}
          value={open}
          label="Inspector"
          idPrefix="inspector"
          onselect={(id) => (open = last = id as Tab)}
        />
        <div
          id="inspector-panel"
          role="tabpanel"
          aria-labelledby="inspector-tab-{open}"
          class="space-y-4 p-3"
        >
          {#if open === 'details'}
            <DetailsPanel
              {document}
              versions={data.versions}
              tags={data.tags}
              allTags={data.allTags}
            />
          {:else if open === 'share' && data.shares}
            <SharePanel
              shares={data.shares}
              canLink={document.can_manage && data.me?.role !== 'child'}
              link={form && 'link' in form ? (form.link ?? null) : null}
            />
          {:else if open === 'ask'}
            <form action={resolve('/ask')} class="space-y-3">
              <div>
                <label class="label" for="question">Question about this document</label>
                <input class="input" id="question" name="q" required />
              </div>
              <input type="hidden" name="document" value={document.id} />
              <button class="btn btn-primary">
                <Icon name="message-square-text" /> Ask
              </button>
            </form>
          {:else if open === 'activity'}
            <ActivityPanel id={document.id} first={data.activity} />
          {:else if open === 'processing'}
            <ProcessingPanel id={document.id} canRun={document.can_edit} />
          {/if}
        </div>
      </aside>
    {/if}
  </div>
</Page>
