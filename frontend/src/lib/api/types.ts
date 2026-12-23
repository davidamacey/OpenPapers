// TODO-contract: contracts/openapi.json does not describe these shapes on this branch. The first
// group mirrors the Pydantic models of the API and search lanes name for name, so each becomes
// components['schemas'][...] at merge. The second group has no model anywhere yet.
import type { Box } from '#lib/viewer/boxes.ts';
import type { components } from './schema';

export type TagList = components['schemas']['TagList'];
export type Tag = components['schemas']['Tag'];
export type YearList = components['schemas']['YearList'];
export type Duplicate = components['schemas']['Duplicate'];
export type DuplicateList = components['schemas']['DuplicateList'];

export type Visibility = 'private' | 'family' | 'household';
export type BlobKind = 'pdf' | 'image' | 'office' | 'email' | 'text' | 'other';
export type BlobState = 'new' | 'processing' | 'ready' | 'failed';
export type Scope = 'mine' | 'shared' | 'family' | 'all';
type Role = 'admin' | 'member' | 'child';
export type Permission = 'view' | 'edit';
export type TeamKey = 'family' | 'kids';
export type Stage =
  'store' | 'analyze' | 'convert' | 'ocr' | 'layout' | 'chunk' | 'embed' | 'classify';
export type StageState = 'queued' | 'running' | 'done' | 'failed' | 'skipped' | 'waiting_gpu';
export type AskErrorCode = 'llm_unavailable' | 'ask_disabled' | 'no_results' | 'not_ready';

export type Refusal = { code: string; message: string };

type PersonRef = { id: string; name: string };

export type Me = {
  id: string;
  name: string;
  email: string | null;
  role: Role;
  ask_enabled: boolean;
};

export type DocumentCard = {
  id: string;
  title: string;
  kind: BlobKind;
  state: BlobState;
  page_count: number | null;
  visibility: Visibility;
  doc_date: string | null;
  added_at: string;
  owner: PersonRef;
  mine: boolean;
};

export type DocumentList = { items: DocumentCard[]; next_cursor: string | null };

export type DocumentDetail = DocumentCard & {
  mime: string;
  size_bytes: number;
  filename: string;
  updated_at: string;
  revision: number;
  sensitive: boolean;
  can_edit: boolean;
  can_manage: boolean;
};

export type PageInfo = {
  page_no: number;
  width_pt: number;
  height_pt: number;
  rotation: number;
};

export type PageList = { items: PageInfo[]; next_cursor: string | null };

export type Version = {
  id: string;
  version_no: number;
  filename: string;
  created_at: string;
  size_bytes: number;
};

export type VersionList = { items: Version[]; next_cursor: string | null };

export type DocumentEvent = {
  state: BlobState;
  stages: { stage: Stage; state: StageState; error_code: string | null }[];
};

export type ShareList = {
  items: { person: PersonRef | null; team: TeamKey | null; permission: Permission }[];
  people: PersonRef[];
};

type DocumentRef = { id: string; title: string; kind: BlobKind };

export type SearchHit = {
  document: DocumentRef;
  page: number;
  chunk: string;
  boxes: Box[];
  snippet: string;
  marks: [number, number][];
  score: number;
};

type FacetValue = { value: string; label: string; count: number };

export type SearchOut = {
  hits: SearchHit[];
  facets: { kind: FacetValue[]; tag: FacetValue[]; year: FacetValue[]; owner: FacetValue[] };
  next_cursor: string | null;
};

type Offered = { n: number; document: DocumentRef; page: number; chunk: string };

/** A passage given to the model; its boxes arrive as the answer cites it. */
export type AskSource = Offered & { boxes: Box[] };

export type AskEvent =
  | { type: 'citations'; citations: Offered[] }
  | { type: 'delta'; text: string }
  | { type: 'cite'; n: number; document: string; page: number; boxes: Box[] }
  | { type: 'done' }
  | { type: 'error'; code: AskErrorCode };

// No model in any lane yet: guesses to be settled with the API lane.

export type ChunkAnchor = { elements: { page: number; box: Box }[] };

export type Email = {
  headers: { label: string; value: string }[];
  body_text: string;
  body_html: string | null;
  attachments: { id: string; filename: string }[];
};

type Link = {
  id: string;
  document_id: string;
  title: string;
  expires_at: string;
  uses: number;
  max_uses: number | null;
  allow_download: boolean;
  revoked: boolean;
};

export type LinkList = { items: Link[]; next_cursor: string | null };

export type Status = {
  counts: { stage: Stage; state: StageState; count: number }[];
  failures: { document_id: string | null; title: string; error_code: string }[];
};

type Source = { id: string; name: string; kind: string; last_scan_at: string | null };

export type SourceList = { items: Source[] };

export type GuestDocument = { title: string; allow_download: boolean; pages: PageInfo[] };
