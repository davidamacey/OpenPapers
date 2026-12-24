import { render } from 'svelte/server';
import { describe, expect, it } from 'vitest';
import { boundSheet, columnName, MAX_COLUMNS, MAX_ROWS, ROW_STEP, type Sheet } from './sheet';
import SheetView from './SheetView.svelte';

const sheet = (rows: number, columns: number, name = 'Budget'): Sheet => ({
  name,
  rows: Array.from({ length: rows }, (_, row) =>
    Array.from({ length: columns }, (_, column) => `r${row}c${column}`)
  ),
  total_rows: rows,
  total_columns: columns
});

describe('boundSheet', () => {
  it('keeps at most 10,000 rows and says that rows are missing', () => {
    const bounded = boundSheet(sheet(MAX_ROWS + 2000, 2));

    expect(MAX_ROWS).toBe(10_000);
    expect(bounded.rows).toHaveLength(MAX_ROWS);
    expect(bounded.cut).toBe(true);
  });

  it('keeps at most the column bound of each row', () => {
    const bounded = boundSheet(sheet(1, MAX_COLUMNS + 5));

    expect(bounded.columns).toBe(MAX_COLUMNS);
    expect(bounded.rows[0]).toHaveLength(MAX_COLUMNS);
    expect(bounded.cut).toBe(true);
  });

  it('says rows are missing when the engine already cut them', () => {
    expect(boundSheet({ ...sheet(2, 2), total_rows: 50_000 }).cut).toBe(true);
    expect(boundSheet(sheet(2, 2)).cut).toBe(false);
  });
});

it('names columns as a spreadsheet does', () => {
  expect([0, 25, 26, 27, 701, 702].map(columnName)).toEqual(['A', 'Z', 'AA', 'AB', 'ZZ', 'AAA']);
});

describe('SheetView', () => {
  it('draws the first rows only and offers the rest', () => {
    const { body } = render(SheetView, { props: { grid: { sheets: [sheet(12_000, 2)] } } });

    expect(body).toContain(`r${ROW_STEP - 1}c0`);
    expect(body).not.toContain(`r${ROW_STEP}c0`);
    expect(body).toContain('Show more rows');
    expect(body).toContain('Only part of this sheet is shown');
  });

  it('shows cell text as text and a tab for each sheet', () => {
    const hostile: Sheet = {
      name: 'One',
      rows: [['<img src=x onerror=alert(1)>']],
      total_rows: 1,
      total_columns: 1
    };

    const { body } = render(SheetView, {
      props: { grid: { sheets: [hostile, sheet(1, 1, 'Two')] } }
    });

    expect(body).not.toContain('<img');
    expect(body).toContain('&lt;img');
    expect(body).toContain('Two');
    expect(body).not.toContain('Show more rows');
  });

  it('says so when a workbook has nothing in it', () => {
    const { body } = render(SheetView, { props: { grid: { sheets: [] } } });

    expect(body).toContain('This spreadsheet is empty');
  });
});
