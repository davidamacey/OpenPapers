// Provenance: the pattern is OpenAudio's frontend/src/lib/components/ui/iconRegistry.ts; the icons
// are OpenPapers' own picks.
/** Lucide icons (ISC), one deep import each so the bundle holds only these. */
import type { LucideIcon } from '@lucide/svelte';
import Activity from '@lucide/svelte/icons/activity';
import ChevronDown from '@lucide/svelte/icons/chevron-down';
import ChevronUp from '@lucide/svelte/icons/chevron-up';
import Copy from '@lucide/svelte/icons/copy';
import Download from '@lucide/svelte/icons/download';
import FileText from '@lucide/svelte/icons/file-text';
import FolderOpen from '@lucide/svelte/icons/folder-open';
import Inbox from '@lucide/svelte/icons/inbox';
import Library from '@lucide/svelte/icons/library';
import Link2 from '@lucide/svelte/icons/link-2';
import LogOut from '@lucide/svelte/icons/log-out';
import Maximize from '@lucide/svelte/icons/maximize';
import MessageSquareText from '@lucide/svelte/icons/message-square-text';
import Plus from '@lucide/svelte/icons/plus';
import RefreshCw from '@lucide/svelte/icons/refresh-cw';
import RotateCw from '@lucide/svelte/icons/rotate-cw';
import Search from '@lucide/svelte/icons/search';
import Settings from '@lucide/svelte/icons/settings';
import Share2 from '@lucide/svelte/icons/share-2';
import SquareDashed from '@lucide/svelte/icons/square-dashed';
import Trash2 from '@lucide/svelte/icons/trash-2';
import TriangleAlert from '@lucide/svelte/icons/triangle-alert';
import Undo2 from '@lucide/svelte/icons/undo-2';
import Upload from '@lucide/svelte/icons/upload';
import X from '@lucide/svelte/icons/x';
import ZoomIn from '@lucide/svelte/icons/zoom-in';
import ZoomOut from '@lucide/svelte/icons/zoom-out';

export const ICONS = {
  activity: Activity,
  'chevron-down': ChevronDown,
  'chevron-up': ChevronUp,
  copy: Copy,
  download: Download,
  'file-text': FileText,
  'folder-open': FolderOpen,
  inbox: Inbox,
  library: Library,
  'link-2': Link2,
  'log-out': LogOut,
  maximize: Maximize,
  'message-square-text': MessageSquareText,
  plus: Plus,
  'refresh-cw': RefreshCw,
  'rotate-cw': RotateCw,
  search: Search,
  settings: Settings,
  'share-2': Share2,
  'square-dashed': SquareDashed,
  'trash-2': Trash2,
  'triangle-alert': TriangleAlert,
  'undo-2': Undo2,
  upload: Upload,
  x: X,
  'zoom-in': ZoomIn,
  'zoom-out': ZoomOut
} satisfies Record<string, LucideIcon>;

export type IconName = keyof typeof ICONS;
