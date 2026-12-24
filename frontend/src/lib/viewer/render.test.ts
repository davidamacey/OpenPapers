import { describe, expect, it } from 'vitest';
import { renderText } from './render';

describe('renderText', () => {
  it('renders markdown without raw HTML or pictures from elsewhere', async () => {
    const html = await renderText(
      '# Hi\n\n<script>x</script>\n\n![a](https://e.example/a.png)',
      'n.md'
    );
    expect(html).toContain('<h1>Hi</h1>');
    expect(html).not.toContain('<script>');
    expect(html).not.toContain('<img');
  });

  it.each(['a.py', 'a.js', 'a.sh', 'a.yml'])('colours the code of %s', async (name) => {
    expect(await renderText('x = 1', name)).toContain('style="color:');
  });

  it('leaves other files, and names that only look like code, as plain text', async () => {
    expect(await renderText('x', 'a.txt')).toBeNull();
    expect(await renderText('x', 'constructor')).toBeNull();
  });
});
