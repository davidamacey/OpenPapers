// Provenance: copied from OpenAudio's frontend/src/lib/navEntries.ts; the entries are OpenPapers'.
import type { IconName } from './components/ui/iconRegistry';

type Href =
  | '/'
  | '/search'
  | '/ask'
  | '/upload'
  | '/shared'
  | '/duplicates'
  | '/trash'
  | '/status'
  | '/settings';

export interface NavGroup {
  label: string;
  items: { href: Href; label: string; icon: IconName }[];
}

export const NAV: NavGroup[] = [
  {
    label: 'Documents',
    items: [
      { href: '/', label: 'Library', icon: 'library' },
      { href: '/search', label: 'Search', icon: 'search' },
      { href: '/ask', label: 'Ask', icon: 'message-square-text' },
      { href: '/upload', label: 'Upload', icon: 'upload' }
    ]
  },
  {
    label: 'Tidy',
    items: [
      { href: '/shared', label: 'Shared', icon: 'share-2' },
      { href: '/duplicates', label: 'Duplicates', icon: 'copy' },
      { href: '/trash', label: 'Trash', icon: 'trash-2' }
    ]
  },
  {
    label: 'System',
    items: [
      { href: '/status', label: 'Status', icon: 'activity' },
      { href: '/settings', label: 'Settings', icon: 'settings' }
    ]
  }
];

/** The nav entry a path belongs to; a document is part of the library. */
export function currentEntry(pathname: string): Href | '' {
  const path = pathname.startsWith('/d/') ? '/' : pathname;
  return (
    NAV.flatMap((g) => g.items).find((i) => path === i.href || path.startsWith(`${i.href}/`))
      ?.href ?? ''
  );
}
