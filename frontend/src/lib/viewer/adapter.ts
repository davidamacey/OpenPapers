export type Adapter = 'pdf' | 'image' | 'email' | 'text' | 'none';

/** Which file of the document is shown: the one that was added, or the PDF made for viewing. */
export type Variant = 'original' | 'view';

const ORIGINALS: Record<string, Adapter> = {
  pdf: 'pdf',
  image: 'image',
  email: 'email',
  text: 'text'
};

/**
 * The viewer for one variant of a document. Kinds the browser cannot show as they are (office
 * files and the rest) are shown as their view PDF. A format nothing reads (`other`) has no pages.
 */
export function adapterFor(kind: string, variant: Variant, hasView: boolean): Adapter {
  if (kind === 'other') return 'none';
  const original = ORIGINALS[kind];
  if (variant === 'original' && original) return original;
  return hasView ? 'pdf' : 'none';
}
