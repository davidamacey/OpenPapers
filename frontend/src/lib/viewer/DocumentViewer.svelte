<!-- Picks the adapter for a document and holds what all of them share: variant, zoom, turn, page. -->
<script lang="ts">
  import type { DocumentDetail, Email, PageInfo, PageList } from '#lib/api/types.ts';
  import EmptyState from '#lib/components/ui/EmptyState.svelte';
  import Icon from '#lib/components/ui/Icon.svelte';
  import Segmented from '#lib/components/ui/Segmented.svelte';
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

<div class="mb-3 flex flex-wrap items-center gap-2">
  {#if document.kind !== 'pdf' && document.kind !== 'other' && hasView}
    <Segmented
      label="Show"
      value={variant}
      options={[
        { value: 'original', label: 'Original' },
        { value: 'view', label: 'PDF' }
      ]}
      onchange={(value) => (variant = value as Variant)}
    />
  {/if}
  {#if adapter !== 'sheet'}
    <div class="flex gap-1">
      <button
        type="button"
        class="btn btn-icon"
        aria-label="Zoom out"
        title="Zoom out"
        onclick={() => (zoom = Math.max(0.5, zoom - 0.25))}
      >
        <Icon name="zoom-out" />
      </button>
      <button
        type="button"
        class="btn btn-icon"
        aria-label="Fit"
        title="Fit"
        onclick={() => (zoom = 1)}
      >
        <Icon name="maximize" />
      </button>
      <button
        type="button"
        class="btn btn-icon"
        aria-label="Zoom in"
        title="Zoom in"
        onclick={() => (zoom = Math.min(3, zoom + 0.25))}
      >
        <Icon name="zoom-in" />
      </button>
      <button
        type="button"
        class="btn btn-icon"
        aria-label="Rotate"
        title="Rotate"
        onclick={() => (rotation = normaliseRotation(rotation + 90))}
      >
        <Icon name="rotate-cw" />
      </button>
    </div>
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
      <div class="grid gap-3 sm:grid-cols-[7rem_minmax(0,1fr)]">
        <div class="hidden sm:block">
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
  <EmptyState
    icon="file-text"
    title="No preview"
    description="This format has no preview. Download the original file to open it."
  />
{:else}
  <EmptyState
    icon="file-text"
    title={STATE[document.state]}
    description="There is nothing to show yet."
  />
{/if}
