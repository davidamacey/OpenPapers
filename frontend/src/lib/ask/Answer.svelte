<!-- Provenance: adapted from OpenSuite's lib/components/portal/AskAnswer.svelte (commit 4752f1a). -->
<script lang="ts">
  import { resolve } from '$app/paths';
  import ErrorState from '#lib/components/ui/ErrorState.svelte';
  import { anchorQuery } from '#lib/viewer/anchor.ts';
  import { citeSegments, type AskState } from './state';

  let { answer }: { answer: AskState } = $props();

  // Each citation with its source: `citeSegments` only makes chips for numbers that have one.
  const segments = $derived(
    citeSegments(answer.text, answer.sources.length).map((segment) =>
      'cite' in segment ? { ...segment, source: answer.sources[segment.cite - 1]! } : segment
    )
  );
</script>

{#if answer.phase === 'waiting'}
  <p class="surface animate-pulse p-4 text-body text-fg-2" role="status">Reading your documents</p>
{/if}
{#if answer.text}
  <div
    class="surface max-w-3xl p-4 text-body break-words whitespace-pre-wrap"
    aria-live="polite"
    aria-busy={answer.phase === 'answering'}
  >
    {#each segments as segment, index (index)}
      {#if 'text' in segment}
        {segment.text}
      {:else}
        <a
          class="chip chip-accent align-baseline hover:border-accent"
          aria-label="Source {segment.cite}"
          href="{resolve('/d/[id]', { id: segment.source.document.id })}{anchorQuery(
            segment.source
          )}"
        >
          {segment.cite}
        </a>
      {/if}
    {/each}
  </div>
{/if}
{#if answer.failure}
  <div class="mt-4"><ErrorState message={answer.failure} /></div>
{/if}
