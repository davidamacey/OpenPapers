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
  <div class="mb-2 flex flex-wrap gap-1" role="group" aria-label="Sheets">
    {#each grid.sheets as { name }, index (index)}
      <button
        type="button"
        class="btn-sm"
        aria-pressed={index === chosen}
        onclick={() => open(index)}
      >
        {name}
      </button>
    {/each}
  </div>
{/if}

{#if !bounded || !bounded.rows.length}
  <p class="text-body text-fg-3">This spreadsheet is empty.</p>
{:else}
  {#if bounded.cut}
    <p class="mb-2 rounded-card border border-warn-line bg-warn-soft p-2 text-meta text-warn-text">
      Only part of this sheet is shown. Download the original file for all of it.
    </p>
  {/if}
  <div class="max-h-[75vh] overflow-auto rounded-control border border-line">
    <table class="border-collapse text-meta" aria-label={sheet?.name}>
      <thead>
        <tr>
          <th scope="col"><span class="sr-only">Row</span></th>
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
    <button type="button" class="btn mt-2" onclick={() => (shown += ROW_STEP)}>
      Show more rows
    </button>
  {/if}
{/if}

<style>
  th,
  td {
    max-width: 20rem;
    padding: 0.25rem 0.5rem;
    border: 1px solid var(--color-line);
    overflow-wrap: anywhere;
    text-align: start;
    vertical-align: top;
    white-space: pre-wrap;
  }

  th {
    background: var(--color-surface-2);
    color: var(--color-fg-3);
    font-weight: 500;
  }
</style>
