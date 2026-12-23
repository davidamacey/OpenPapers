<script lang="ts">
  import Page from '#lib/components/Page.svelte';
  import { STAGE, STAGE_STATE } from '#lib/words.ts';

  let { data } = $props();
</script>

<Page title="Status" problem={data.problem}>
  {#if data.data}
    <div class="grid">
      <section class="panel stack">
        <h2>Pipeline</h2>
        <table>
          <tbody>
            {#each data.data.counts as row (`${row.stage}:${row.state}`)}
              <tr>
                <th>{STAGE[row.stage]}</th><td>{STAGE_STATE[row.state]}</td><td>{row.count}</td>
              </tr>
            {/each}
          </tbody>
        </table>
      </section>
      <section class="panel stack">
        <h2>Failures</h2>
        <table>
          <tbody>
            {#each data.data.failures as failure (`${failure.stage}:${failure.error_code}`)}
              <tr>
                <th>{STAGE[failure.stage]}</th>
                <td class="problem">{failure.error_code ?? 'unknown'}</td>
                <td>{failure.count}</td>
              </tr>
            {:else}
              <tr><td>No failures.</td></tr>
            {/each}
          </tbody>
        </table>
        {#if data.data.waiting_gpu}
          <p>{data.data.waiting_gpu} waiting for the graphics card.</p>
        {/if}
      </section>
    </div>
  {/if}
</Page>

<style>
  h2 {
    margin: 0;
    font-size: 1.1rem;
  }

  p {
    margin: 0;
    overflow-wrap: anywhere;
  }

  th {
    text-align: left;
    padding-right: 1rem;
  }

  td {
    padding-right: 1rem;
    overflow-wrap: anywhere;
  }
</style>
