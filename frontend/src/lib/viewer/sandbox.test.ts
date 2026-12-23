import { describe, expect, it } from 'vitest';
import { sandboxDocument } from './sandbox';

describe('sandboxDocument', () => {
  it('forbids everything but inline styles and embedded pictures', () => {
    const html = sandboxDocument('<p>hi</p>');
    expect(html).toContain(
      `content="default-src 'none'; img-src data:; style-src 'unsafe-inline'"`
    );
    expect(html.indexOf('Content-Security-Policy')).toBeLessThan(html.indexOf('<p>hi</p>'));
  });
});
