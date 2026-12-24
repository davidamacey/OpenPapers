import { describe, expect, it } from 'vitest';
import { fromGate, identityMark, leavePage } from './gate';

const visitor = (more: Record<string, string> = {}) =>
  new Headers({
    'remote-user': 'dana',
    'remote-email': 'dana@example.test',
    'remote-name': 'Dana',
    'remote-groups': 'Family',
    'x-gate-secret': 'made-up-for-the-test',
    ...more
  });

describe('fromGate', () => {
  it('needs the name and the secret', () => {
    expect(fromGate(visitor())).toBe(true);
    expect(fromGate(new Headers({ 'remote-user': 'dana' }))).toBe(false);
    expect(fromGate(new Headers({ 'x-gate-secret': 'made-up-for-the-test' }))).toBe(false);
  });
});

describe('identityMark', () => {
  it('is the same for the same visitor', () => {
    expect(identityMark(visitor())).toBe(identityMark(visitor()));
  });

  it.each([
    ['remote-user', 'eli'],
    ['remote-groups', 'Kids'],
    ['remote-name', 'Dana H'],
    ['remote-email', 'd@example.test']
  ])('changes with %s', (name, value) => {
    expect(identityMark(visitor({ [name]: value }))).not.toBe(identityMark(visitor()));
  });

  it('does not hold the secret', () => {
    const other = visitor({ 'x-gate-secret': 'another' });
    expect(identityMark(other)).toBe(identityMark(visitor()));
  });
});

describe('leavePage', () => {
  it('sends the browser on to the gate, escaped', async () => {
    const page = leavePage('https://auth.home.test/logout?rd=a&b="<');

    expect(page?.headers.get('content-type')).toBe('text/html; charset=utf-8');
    const html = await page!.text();
    expect(html).toContain('content="0;url=https://auth.home.test/logout?rd=a&amp;b=%22%3C"');
    expect(html).not.toContain('b="<');
  });

  it.each(['', 'javascript:alert(1)', '/signin', 'not a url'])('goes nowhere for %j', (url) => {
    expect(leavePage(url)).toBeNull();
  });
});
