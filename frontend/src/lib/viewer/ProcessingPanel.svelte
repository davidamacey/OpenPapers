<!-- The stages as the server streams them (`GET /v1/documents/{id}/events`). -->
<script lang="ts">
  import type { DocumentEvent } from '#lib/api/types.ts';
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
  <p>{STATE[latest.state]}</p>
  <ul>
    {#each latest.stages as stage (stage.stage)}
      <li>
        {STAGE[stage.stage]}: {STAGE_STATE[stage.state]}
        {#if stage.error_code}<span class="problem">{stage.error_code}</span>{/if}
      </li>
    {/each}
  </ul>
{:else}
  <p class="soft">Loading</p>
{/if}

{#if canRun}
  <form method="POST" action="?/reprocess"><button class="chip">Process again</button></form>
{/if}
