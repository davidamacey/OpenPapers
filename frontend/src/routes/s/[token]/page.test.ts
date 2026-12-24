import { render } from 'svelte/server';
import { describe, expect, it } from 'vitest';
import Guest from './+page.svelte';

describe('the guest page', () => {
  // `no-referrer` makes a browser send `Origin: null` with the page's own form, which the server
  // refuses as another site's. `strict-origin` names the site and never the path with the token.
  it('tells its origin, and only that, when the link is opened', () => {
    const props = { data: { token: 't', document: null }, form: null };

    const { head } = render(Guest, { props: props as never });

    expect(head).toContain('<meta name="referrer" content="strict-origin"');
  });
});
