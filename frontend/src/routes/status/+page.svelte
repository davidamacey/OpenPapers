<script lang="ts">
  import Page from '#lib/components/Page.svelte';
  import { STAGE, STAGE_STATE } from '#lib/words.ts';

  let { data } = $props();
</script>

<Page
  title="Status"
  description="Where every document is in the reading pipeline."
  problem={data.problem}
>
  {#if data.data}
    <div class="grid items-start gap-4 lg:grid-cols-2">
      <section class="surface p-3">
        <h2 class="mb-2 text-title font-semibold">Pipeline</h2>
        <table class="w-full text-body">
          <tbody class="divide-y divide-line">
            {#each data.data.counts as row (`${row.stage}:${row.state}`)}
              <tr>
                <th class="py-1.5 pr-3 text-left font-normal">{STAGE[row.stage]}</th>
                <td class="py-1.5 pr-3 text-fg-2">{STAGE_STATE[row.state]}</td>
                <td class="py-1.5 text-right tabular-nums">{row.count}</td>
              </tr>
            {/each}
          </tbody>
        </table>
      </section>
      <section class="surface p-3">
        <h2 class="mb-2 text-title font-semibold">Failures</h2>
        <table class="w-full text-body">
          <tbody class="divide-y divide-line">
            {#each data.data.failures as failure (`${failure.stage}:${failure.error_code}`)}
              <tr>
                <th class="py-1.5 pr-3 text-left font-normal">{STAGE[failure.stage]}</th>
                <td class="py-1.5 pr-3 break-words text-danger-text">
                  {failure.error_code ?? 'unknown'}
                </td>
                <td class="py-1.5 text-right tabular-nums">{failure.count}</td>
              </tr>
            {:else}
              <tr><td class="py-1.5 text-fg-3">No failures.</td></tr>
            {/each}
          </tbody>
        </table>
        {#if data.data.waiting_gpu}
          <p class="mt-3 text-meta text-warn-text">
            {data.data.waiting_gpu} waiting for the graphics card.
          </p>
        {/if}
      </section>
    </div>
  {/if}
</Page>
