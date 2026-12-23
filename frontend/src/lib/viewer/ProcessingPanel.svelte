<!-- The stages as the server streams them (`GET /v1/documents/{id}/events`). -->
<script lang="ts">
  import type { DocumentEvent } from '#lib/api/types.ts';
  import Icon from '#lib/components/ui/Icon.svelte';
  import { STAGE, STAGE_STATE, STATE } from '#lib/words.ts';

  let { id, canRun }: { id: string; canRun: boolean } = $props();

  let latest = $state<DocumentEvent | null>(null);

  $effect(() => {
    const events = new EventSource(`/v1/documents/${id}/events`);
    events.addEventListener('state', (event) => {
      latest = JSON.parse(event.data) as DocumentEvent;
      // Nothing more will change: leaving it open would only reconnect.
      if (latest.state === 'ready' || latest.state === 'failed') events.close();
    });
    return () => events.close();
  });
</script>

{#if latest}
  <p class="text-title font-semibold">{STATE[latest.state]}</p>
  <ul class="divide-y divide-line">
    {#each latest.stages as stage (stage.stage)}
      <li class="flex flex-wrap items-center justify-between gap-2 py-1.5 text-body">
        <span>{STAGE[stage.stage]}</span>
        <span class="flex items-center gap-1.5">
          {#if stage.error_code}<span class="chip chip-danger">{stage.error_code}</span>{/if}
          <span
            class="chip {stage.state === 'done'
              ? 'chip-success'
              : stage.state === 'failed'
                ? 'chip-danger'
                : stage.state === 'running'
                  ? 'chip-accent'
                  : ''}"
          >
            {STAGE_STATE[stage.state]}
          </span>
        </span>
      </li>
    {/each}
  </ul>
{:else}
  <p class="text-body text-fg-3" role="status">Loading</p>
{/if}

{#if canRun}
  <form method="POST" action="?/reprocess">
    <button class="btn"><Icon name="refresh-cw" /> Process again</button>
  </form>
{/if}
