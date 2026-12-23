<!-- Picks the adapter for a document and holds what all of them share: variant, zoom, turn, page. -->
<script lang="ts">
  import type { DocumentDetail, Email, PageInfo, PageList } from '#lib/api/types.ts';
  import LoadMore from '#lib/library/LoadMore.svelte';
  import { STATE } from '#lib/words.ts';
  import { adapterFor, type Variant } from './adapter';
  import { normaliseRotation, type Box, type Rotation } from './boxes';
  import EmailView from './EmailView.svelte';
  import ImageView from './ImageView.svelte';
  import PdfView from './PdfView.svelte';
  import SheetLoader from './SheetLoader.svelte';
  import TextView from './TextView.svelte';
  import Thumbnails from './Thumbnails.svelte';

  let {
    document,
    pageList,
    email,
    start,
    boxes
  }: {
    document: DocumentDetail;
    pageList: PageList | null;
    email: Email | null;
    start: number;
    boxes: Map<number, Box[]>;
  } = $props();

  // A link that draws boxes is about the view PDF, whose coordinates they are.
  let variant = $derived<Variant>(boxes.size ? 'view' : 'original');
  let zoom = $state(1);
  let rotation = $state<Rotation>(0);
  let current = $derived(start);

  const pages = $derived(pageList?.items ?? []);
  // The view PDF is there once processing is done.
  const hasView = $derived(document.state === 'ready');
  const adapter = $derived(adapterFor(document.kind, variant, hasView, document.has_sheet));
  const file = $derived(`/v1/documents/${document.id}/file?variant=${variant}`);
  const imageUrl = (size: 'thumb' | 'page') => (n: number) =>
    `/v1/documents/${document.id}/pages/${n}/image?size=${size}`;

  function show(n: number): void {
    if (n >= 1 && n <= (document.page_count ?? pages.length)) current = n;
  }

  function keys(event: KeyboardEvent): void {
    const typing = (event.target as HTMLElement).closest('input, textarea, select');
    if (typing || event.ctrlKey || event.metaKey || event.altKey) return;
    if (event.key === 'j') show(current + 1);
    else if (event.key === 'k') show(current - 1);
  }
</script>

<svelte:window onkeydown={keys} />

<div class="row tools">
  {#if document.kind !== 'pdf' && document.kind !== 'other' && hasView}
    <button
      class="chip"
      aria-pressed={variant === 'original'}
      onclick={() => (variant = 'original')}
    >
      Original
    </button>
    <button class="chip" aria-pressed={variant === 'view'} onclick={() => (variant = 'view')}>
      PDF
    </button>
  {/if}
  {#if adapter !== 'sheet'}
    <button class="chip" onclick={() => (zoom = Math.max(0.5, zoom - 0.25))}>Zoom out</button>
    <button class="chip" onclick={() => (zoom = 1)}>Fit</button>
    <button class="chip" onclick={() => (zoom = Math.min(3, zoom + 0.25))}>Zoom in</button>
    <button class="chip" onclick={() => (rotation = normaliseRotation(rotation + 90))}>
      Rotate
    </button>
  {/if}
</div>

{#if adapter === 'pdf'}
  <LoadMore
    first={pages}
    cursor={pageList?.next_cursor ?? null}
    url="/v1/documents/{document.id}/pages"
    items={(answer: PageList) => answer.items}
  >
    {#snippet list(shown: PageInfo[])}
      <div class="split">
        <div class="rail">
          <Thumbnails pages={shown} {current} imageUrl={imageUrl('thumb')} onpick={show} />
        </div>
        <PdfView
          url="/v1/documents/{document.id}/file?variant=view"
          {zoom}
          {rotation}
          {boxes}
          bind:page={current}
        />
      </div>
    {/snippet}
  </LoadMore>
{:else if adapter === 'image'}
  <ImageView src={file} title={document.title} {zoom} {rotation} />
{:else if adapter === 'email' && email}
  <EmailView {email} />
{:else if adapter === 'text'}
  <TextView src={file} filename={document.filename} />
{:else if adapter === 'sheet'}
  <SheetLoader src="/v1/documents/{document.id}/sheet" />
{:else if document.kind === 'other' && hasView}
  <p class="notice panel">This format has no preview. Download the original file to open it.</p>
{:else}
  <p class="notice panel">{STATE[document.state]}. There is nothing to show yet.</p>
{/if}

<style>
  .tools {
    margin-bottom: 0.75rem;
  }

  .split {
    display: grid;
    grid-template-columns: 7rem minmax(0, 1fr);
    gap: 0.75rem;
  }

  @media (max-width: 599.98px) {
    .split {
      grid-template-columns: minmax(0, 1fr);
    }

    .rail {
      display: none;
    }
  }
</style>
