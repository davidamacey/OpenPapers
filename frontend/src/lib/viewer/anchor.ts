import type { ChunkAnchor } from '#lib/api/types.ts';
import { cropOf, type Box } from './boxes';

/** Where a link into a document points: a page, and a chunk (or one element of it) or a region. */
export type Anchor = {
  page: number;
  chunk: string | null;
  element: number | null;
  region: Box | null;
};

function count(value: string | null): number | null {
  return value && /^\d{1,6}$/.test(value) ? Number(value) : null;
}

function region(value: string | null): Box | null {
  const parts = value?.split(',') ?? [];
  if (parts.length !== 4 || parts.some((part) => !part.trim())) return null;
  const [x0, y0, x1, y1] = parts.map(Number) as Box;
  return x0 >= 0 && y0 >= 0 && x1 <= 1 && y1 <= 1 && x0 < x1 && y0 < y1 ? [x0, y0, x1, y1] : null;
}

export function readAnchor(params: URLSearchParams): Anchor {
  return {
    page: Math.max(1, count(params.get('page')) ?? 1),
    chunk: params.get('hl') || null,
    element: count(params.get('el')),
    region: region(params.get('region'))
  };
}

/** The query of a link into a document; `readAnchor` reads it back. */
export function anchorQuery(anchor: {
  page: number;
  chunk?: string | null;
  element?: number | null;
  boxes?: Box[];
}): `?${string}` {
  const params = new URLSearchParams({ page: String(anchor.page) });
  if (anchor.chunk) params.set('hl', anchor.chunk);
  if (anchor.element !== undefined && anchor.element !== null) {
    params.set('el', String(anchor.element));
  }
  // Drawn when the chunk's own elements cannot be had.
  if (anchor.boxes?.length) params.set('region', cropOf(anchor.boxes, 0).join(','));
  return `?${params}`;
}

/** The boxes a deep link draws, by page. */
export function anchorBoxes(anchor: Anchor, chunk: ChunkAnchor | null): Map<number, Box[]> {
  const pages = new Map<number, Box[]>();
  const elements = chunk?.elements ?? [];
  const wanted = anchor.element === null ? elements : elements.slice(anchor.element).slice(0, 1);
  for (const { page, box } of wanted) pages.set(page, [...(pages.get(page) ?? []), box]);
  if (!pages.size && anchor.region) pages.set(anchor.page, [anchor.region]);
  return pages;
}
