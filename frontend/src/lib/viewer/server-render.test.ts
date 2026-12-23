import { describe, expect, it } from 'vitest';

// The server renders every adapter's page before the browser does. A module that reads `window`
// while it loads takes the whole web server down with it.
describe('the viewer on the server', () => {
  it.each([
    ['PdfView', () => import('./PdfView.svelte')],
    ['ImageView', () => import('./ImageView.svelte')],
    ['EmailView', () => import('./EmailView.svelte')],
    ['TextView', () => import('./TextView.svelte')],
    ['SheetView', () => import('./SheetView.svelte')]
  ])('loads %s without a browser', async (_name, load) => {
    expect((await load()).default).toBeTypeOf('function');
  });
});
