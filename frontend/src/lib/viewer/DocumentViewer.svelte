<!-- Picks the adapter for a document and holds what all of them share: variant, zoom, turn, page. -->
<script lang="ts">
  import type { DocumentDetail, Email, PageInfo } from '#lib/api/types.ts';
  import { adapterFor, type Variant } from './adapter';
  import { normaliseRotation, type Box, type Rotation } from './boxes';
  import EmailView from './EmailView.svelte';
  import ImageView from './ImageView.svelte';
  import PageImages from './PageImages.svelte';
  import TextView from './TextView.svelte';
  import Thumbnails from './Thumbnails.svelte';

  let {
    document,
    pages,
    email,
    start,
    boxes
  }: {
    document: DocumentDetail;
    pages: PageInfo[];
    email: Email | null;
    start: number;
    boxes: Map<number, Box[]>;
  } = $props();

  // A link that draws boxes is about the view PDF, whose coordinates they are.
  let variant = $derived<Variant>(boxes.size ? 'view' : 'original');
  let zoom = $state(1);
  let rotation = $state<Rotation>(0);
  let current = $derived(start);

  const adapter = $derived(adapterFor(document.kind, variant, document.has_view));
  const file = $derived(`/v1/documents/${document.id}/file?variant=${variant}`);
  const imageUrl = (size: 'thumb' | 'page') => (n: number) =>
    `/v1/documents/${document.id}/pages/${n}/image?size=${size}`;

  function show(n: number): void {
    if (!pages.some((page) => page.n === n)) return;
    current = n;
    window.document.getElementById(`page-${n}`)?.scrollIntoView({ block: 'start' });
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
  {#if document.kind !== 'pdf' && document.has_view}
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
  <button class="chip" onclick={() => (zoom = Math.max(0.5, zoom - 0.25))}>Zoom out</button>
  <button class="chip" onclick={() => (zoom = 1)}>Fit</button>
  <button class="chip" onclick={() => (zoom = Math.min(3, zoom + 0.25))}>Zoom in</button>
  <button class="chip" onclick={() => (rotation = normaliseRotation(rotation + 90))}>Rotate</button>
</div>

{#if adapter === 'pdf'}
  <div class="split">
    <div class="rail">
      <Thumbnails {pages} {current} imageUrl={imageUrl('thumb')} onpick={show} />
    </div>
    <div class="scroll">
      <PageImages {pages} {start} {zoom} {rotation} {boxes} imageUrl={imageUrl('page')} />
    </div>
  </div>
{:else if adapter === 'image'}
  <ImageView src={file} title={document.title} {zoom} {rotation} />
{:else if adapter === 'email' && email}
  <EmailView {email} />
{:else if adapter === 'text'}
  <TextView src={file} />
{:else}
  <p class="notice panel">{document.state_label}. There is nothing to show yet.</p>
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

  .scroll {
    max-height: 80vh;
    overflow: auto;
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
