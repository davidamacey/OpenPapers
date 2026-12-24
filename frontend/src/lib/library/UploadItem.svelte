<!-- One file on its way: bytes sent, then the processing state, asked again until it settles. -->
<script lang="ts">
  import { onDestroy, onMount } from 'svelte';
  import { resolve } from '$app/paths';
  import type { DocumentDetail } from '#lib/api/types.ts';
  import { STATE } from '#lib/words.ts';
  import { uploadFile, type UploadFields, type UploadResult } from './upload';

  const POLL_MS = 2000;
  const MAX_POLLS = 900;

  let { file, fields }: { file: File; fields: UploadFields } = $props();

  let share = $state(0);
  let result = $state<UploadResult | null>(null);
  let stateLabel = $state('');
  let timer: ReturnType<typeof setTimeout> | undefined;
  let gone = false;

  async function poll(id: string, left: number): Promise<void> {
    const answer = await fetch(`/v1/documents/${id}`).catch(() => null);
    const document = answer?.ok ? ((await answer.json()) as DocumentDetail) : null;
    if (gone) return;
    if (document) stateLabel = STATE[document.state];
    if (left > 0 && (!document || document.state === 'new' || document.state === 'processing')) {
      timer = setTimeout(() => void poll(id, left - 1), POLL_MS);
    }
  }

  async function send(keepBoth: boolean): Promise<void> {
    share = 0;
    result = null;
    result = await uploadFile(file, { ...fields, keepBoth }, (sent) => (share = sent));
    if (result.outcome === 'accepted' && !gone) await poll(result.document.id, MAX_POLLS);
  }

  onMount(() => void send(false));
  onDestroy(() => {
    gone = true;
    clearTimeout(timer);
  });
</script>

<li class="surface flex flex-col gap-2 p-3">
  <p class="truncate text-body font-medium" title={file.name}>{file.name}</p>
  {#if !result}
    <progress class="progress" value={share} max="1" aria-label="Sending {file.name}"></progress>
  {:else if result.outcome === 'accepted'}
    <div class="flex flex-wrap items-center justify-between gap-2">
      <span class="text-meta text-fg-2" aria-live="polite">{stateLabel || 'Received'}</span>
      <a class="btn-sm" href={resolve('/d/[id]', { id: result.document.id })}>Open</a>
    </div>
  {:else if result.outcome === 'duplicate'}
    <p class="text-meta text-warn-text">{result.message}</p>
    <div class="flex flex-wrap gap-2">
      <a class="btn-sm" href={resolve('/d/[id]', { id: result.document.id })}>
        Open the one you have
      </a>
      <button type="button" class="btn-sm" onclick={() => send(true)}>Keep both</button>
    </div>
  {:else}
    <p class="text-meta text-danger-text" role="alert">{result.message}</p>
    <button type="button" class="btn-sm self-start" onclick={() => send(fields.keepBoth)}>
      Try again
    </button>
  {/if}
</li>
