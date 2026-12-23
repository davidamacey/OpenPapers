<script lang="ts">
  import { resolve } from '$app/paths';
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
        {#each data.data.failures as failure, index (index)}
          <p>
            {#if failure.document_id}
              <a href={resolve('/d/[id]', { id: failure.document_id })}>{failure.title}</a>
            {:else}
              {failure.title}
            {/if}
            <span class="problem">{failure.error_code}</span>
          </p>
        {:else}
          <p>No failures.</p>
        {/each}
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
  }

  a {
    color: var(--accent);
  }
</style>
