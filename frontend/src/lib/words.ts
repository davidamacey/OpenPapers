// Provenance: periodOf copied from OpenSuite's frontend/src/lib/words.ts (commit 4752f1a).

import type {
  Activity,
  BlobKind,
  BlobState,
  Permission,
  Scope,
  Stage,
  StageState,
  TeamKey,
  Visibility
} from './api/types';

/** The part of the visitor's day; each has its own background. */
export type Period = 'morning' | 'day' | 'evening' | 'night';

export function periodOf(now: Date): Period {
  const hour = now.getHours();
  if (hour >= 5 && hour < 11) return 'morning';
  if (hour >= 11 && hour < 17) return 'day';
  if (hour >= 17 && hour < 21) return 'evening';
  return 'night';
}

/** A stored date or time as the visitor writes dates. */
export function dayOf(value: string | null): string {
  if (!value) return '';
  // A date with no time is read as midnight UTC: shown in UTC it stays the day that was written.
  const timeZone = value.includes('T') ? undefined : 'UTC';
  return new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeZone }).format(
    new Date(value)
  );
}

/** A stored time, to the minute, as the visitor writes it. */
export function momentOf(value: string): string {
  return new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' }).format(
    new Date(value)
  );
}

export function sizeOf(bytes: number): string {
  const [unit, value] =
    bytes < 1_000_000
      ? (['kilobyte', bytes / 1000] as const)
      : (['megabyte', bytes / 1e6] as const);
  return new Intl.NumberFormat(undefined, {
    style: 'unit',
    unit,
    maximumFractionDigits: 1
  }).format(value);
}

// The words for the contract's value lists. Typed by the list, so a new value does not compile
// until it has a word. The API sends values, not labels.
export const VISIBILITY: Record<Visibility, string> = {
  private: 'Only me',
  family: 'Family',
  household: 'Household'
};

export const SCOPE: Record<Scope, string> = {
  all: 'All',
  mine: 'Mine',
  shared: 'Shared with me',
  family: 'Family'
};

export const KIND: Record<BlobKind, string> = {
  pdf: 'PDF',
  image: 'Image',
  office: 'Office',
  email: 'E-mail',
  text: 'Text',
  other: 'Other'
};

export const STATE: Record<BlobState, string> = {
  new: 'Waiting',
  processing: 'Processing',
  ready: 'Ready',
  failed: 'Failed'
};

export const STAGE: Record<Stage, string> = {
  store: 'Store',
  analyze: 'Analyse',
  convert: 'Convert',
  ocr: 'Read scanned text',
  layout: 'Layout',
  chunk: 'Split',
  embed: 'Index',
  classify: 'Classify'
};

export const STAGE_STATE: Record<StageState, string> = {
  queued: 'Waiting',
  running: 'Running',
  done: 'Done',
  failed: 'Failed',
  skipped: 'Not needed',
  waiting_gpu: 'Waiting for the graphics card'
};

export const PERMISSION: Record<Permission, string> = { view: 'May view', edit: 'May edit' };

export const TEAM: Record<TeamKey, string> = { family: 'Family', kids: 'Kids' };

const ACTION: Record<Activity['action'], string> = {
  view: 'Viewed',
  download: 'Downloaded',
  share: 'Shared',
  unshare: 'Sharing removed',
  link_create: 'Link made',
  link_open: 'Link opened',
  link_revoke: 'Link revoked',
  delete: 'Moved to the trash',
  restore: 'Restored',
  ask_cited: 'Used in an answer'
};

/** One line of a document's activity: who, then what. */
export function activityOf(entry: Activity): string {
  const who = entry.actor?.name ?? (entry.via_link ? 'Somebody with a link' : 'A former account');
  let what = ACTION[entry.action];
  if (entry.refused) what = 'Wrong passphrase for a link';
  else if (entry.visibility) what = `Visibility set to ${VISIBILITY[entry.visibility]}`;
  return `${who}: ${what}`;
}

/** The admin's switch for what the purge of the trash does with stored originals. */
export const ORIGINALS = {
  label: 'Also delete the original file when a document leaves the trash for good',
  note:
    'A document leaves for good after 30 days in the trash. With this on, the copy of its file ' +
    'that OpenPapers stored is deleted too, unless another document still uses it. Files in ' +
    'mounted library folders are never deleted; only the copies OpenPapers stored are removed. ' +
    'It starts with the next nightly clean-up, and a deleted file cannot be brought back.'
};

/** What the trash page says is removed; null when the household's setting could not be read. */
export function trashNotice(deletesOriginals: boolean | null): string {
  const removed = 'What is here is removed for good after 30 days';
  if (deletesOriginals === null) return `${removed}.`;
  if (!deletesOriginals) return `${removed}. The original files OpenPapers stored are kept.`;
  return (
    `${removed}, with the original files OpenPapers stored. A file another document still uses ` +
    'is kept, and files in mounted library folders are never deleted.'
  );
}

export const options = <Value extends string>(words: Record<Value, string>) =>
  (Object.entries(words) as [Value, string][]).map(([value, label]) => ({ value, label }));
