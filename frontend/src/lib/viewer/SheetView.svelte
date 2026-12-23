<!-- A spreadsheet as a grid: one sheet at a time, its first rows first (`sheet.ts`). -->
<script lang="ts">
  import { boundSheet, columnName, ROW_STEP, type SheetGrid } from './sheet';

  let { grid }: { grid: SheetGrid } = $props();

  let chosen = $state(0);
  let shown = $state(ROW_STEP);

  const sheet = $derived(grid.sheets[chosen] ?? grid.sheets[0]);
  const bounded = $derived(sheet && boundSheet(sheet));
  const columns = $derived(Array.from({ length: bounded?.columns ?? 0 }, (_, index) => index));

  function open(index: number): void {
    chosen = index;
    shown = ROW_STEP;
  }
</script>

{#if grid.sheets.length > 1}
  <div class="row">
    {#each grid.sheets as { name }, index (index)}
      <button class="chip" aria-pressed={index === chosen} onclick={() => open(index)}>
        {name}
      </button>
    {/each}
  </div>
{/if}

{#if !bounded || !bounded.rows.length}
  <p class="notice panel">This spreadsheet is empty.</p>
{:else}
  {#if bounded.cut}
    <p class="notice panel">
      Only part of this sheet is shown. Download the original file for all of it.
    </p>
  {/if}
  <div class="grid panel">
    <table aria-label={sheet?.name}>
      <thead>
        <tr>
          <th scope="col"><span class="visually-hidden">Row</span></th>
          {#each columns as column (column)}
            <th scope="col">{columnName(column)}</th>
          {/each}
        </tr>
      </thead>
      <tbody>
        {#each bounded.rows.slice(0, shown) as cells, row (row)}
          <tr>
            <th scope="row">{row + 1}</th>
            {#each columns as column (column)}
              <td>{cells[column] ?? ''}</td>
            {/each}
          </tr>
        {/each}
      </tbody>
    </table>
  </div>
  {#if shown < bounded.rows.length}
    <button class="chip" onclick={() => (shown += ROW_STEP)}>Show more rows</button>
  {/if}
{/if}

<style>
  .grid {
    max-height: 75vh;
    overflow: auto;
  }

  table {
    border-collapse: collapse;
    font-size: 0.9rem;
  }

  th,
  td {
    max-width: 20rem;
    padding: 0.25rem 0.6rem;
    border: 1px solid var(--edge);
    overflow-wrap: anywhere;
    text-align: start;
    vertical-align: top;
    white-space: pre-wrap;
  }

  th {
    color: var(--soft);
    font-weight: 500;
  }
</style>
