/** What the browser may reach through the web, and nothing else: the API stays on loopback. */
const ID = '[0-9a-fA-F]{8}-(?:[0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12}';
const ALLOWED: [string, RegExp][] = [
  ['GET', new RegExp('^/v1/documents$')],
  ['GET', new RegExp(`^/v1/documents/${ID}$`)],
  ['GET', new RegExp(`^/v1/documents/${ID}/(file|pages|email|sheet|events|pages/\\d{1,6}/image)$`)],
  ['GET', new RegExp(`^/v1/documents/${ID}/(versions|activity)$`)],
  ['POST', new RegExp(`^/v1/documents/${ID}/versions$`)],
  ['GET', new RegExp('^/v1/links$')],
  ['GET', new RegExp('^/v1/search$')],
  ['POST', new RegExp('^/v1/uploads$')],
  ['POST', new RegExp('^/v1/ask$')]
];

export function mayProxy(method: string, pathname: string): boolean {
  return ALLOWED.some(([allowed, path]) => allowed === method && path.test(pathname));
}

/**
 * A change asked for by another site. A browser names its origin on every such request; other
 * apps on this host count as the same site to cookies, so the origin is what tells them apart.
 */
export function isForeignOrigin(method: string, origin: string | null, host: string): boolean {
  if (method === 'GET' || method === 'HEAD' || origin === null) return false;
  return URL.parse(origin)?.host !== host;
}

/** Only the named headers cross the web, in either direction. */
export function pick(from: Headers, names: readonly string[]): Headers {
  const sent = new Headers();
  for (const name of names) {
    const value = from.get(name);
    if (value) sent.set(name, value);
  }
  return sent;
}

/** Where to go after signing in: a path of this site, or home. */
export function safeNext(next: string | null): `/${string}` {
  return next?.startsWith('/') && !/^\/[/\\]/.test(next) ? (next as `/${string}`) : '/';
}

export const FORWARDED = [
  'accept',
  'content-type',
  'content-length',
  'range',
  'if-range',
  'if-none-match'
] as const;

const RETURNED = [
  'content-type',
  'content-length',
  'content-range',
  'content-disposition',
  'content-security-policy',
  'x-content-type-options',
  'accept-ranges',
  'etag',
  'cache-control',
  'retry-after'
] as const;

/** Pass an API answer to the browser as it is, streamed, with only the named headers. */
export function passOn(answer: Response): Response {
  const headers = pick(answer.headers, RETURNED);
  if (!headers.has('cache-control')) headers.set('cache-control', 'no-store');
  // Ask streams words as they are written: no proxy in between may hold them back.
  headers.set('x-accel-buffering', 'no');
  return new Response(answer.body, { status: answer.status, headers });
}
