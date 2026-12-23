<!-- Provenance: adapted from OpenSuite's lib/components/portal/AskAnswer.svelte (commit 4752f1a). -->
<script lang="ts">
  import { resolve } from '$app/paths';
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
  <p class="notice panel" role="status">Reading your documents</p>
{/if}
{#if answer.text}
  <div class="panel answer" aria-live="polite" aria-busy={answer.phase === 'answering'}>
    {#each segments as segment, index (index)}
      {#if 'text' in segment}
        {segment.text}
      {:else}
        <a
          class="cite"
          href="{resolve('/d/[id]', { id: segment.source.document.id })}{anchorQuery(
            segment.source
          )}"
        >
          [{segment.cite}]
        </a>
      {/if}
    {/each}
  </div>
{/if}
{#if answer.failure}
  <p class="notice panel problem" role="alert">{answer.failure}</p>
{/if}

<style>
  .answer {
    max-width: 45rem;
    margin: 1rem auto;
    padding: 1.25rem;
    white-space: pre-wrap;
    overflow-wrap: anywhere;
  }

  .cite {
    color: var(--accent);
    font-weight: 700;
  }
</style>
