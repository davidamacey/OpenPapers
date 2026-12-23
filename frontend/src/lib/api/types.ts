// TODO-contract: every shape here is written by hand because contracts/openapi.json does not
// describe these routes yet. When it does, each type becomes components['schemas'][...].
import type { Box } from '#lib/viewer/boxes.ts';

/** A choice the API offers: the web never keeps its own list. */
export type Option = { value: string; label: string };

export type Refusal = { code: string; message: string };

export type Me = {
  display_name: string;
  ask_enabled: boolean;
  is_admin: boolean;
  can_upload: boolean;
  can_link: boolean;
  default_visibility: string;
  visibility_options: Option[];
};

export type DocumentCard = {
  id: string;
  title: string;
  kind: string;
  date: string | null;
  added_at: string;
  owner_name: string;
  mine: boolean;
  visibility: string;
  visibility_label: string;
  page_count: number | null;
  state: string;
  state_label: string;
  tags: string[];
};

export type DocumentPage = {
  items: DocumentCard[];
  next_cursor: string | null;
  facets: { scopes: Option[]; tags: Option[]; years: Option[]; kinds: Option[] };
};

type Stage = { label: string; state_label: string; error_label: string | null };

type Activity = { at: string; actor_name: string; action_label: string };

export type DocumentDetail = DocumentCard & {
  can_edit: boolean;
  can_delete: boolean;
  can_share: boolean;
  has_view: boolean;
  source_name: string;
  filename: string;
  size_bytes: number;
  stages: Stage[];
  activity: Activity[];
};

export type PageInfo = { n: number; width_pt: number; height_pt: number };

export type PageList = { items: PageInfo[]; next_cursor: string | null };

export type Version = {
  version_no: number;
  filename: string;
  created_at: string;
  created_by_name: string;
};

export type ChunkAnchor = { elements: { page: number; box: Box }[] };

export type Email = {
  headers: Option[];
  body_text: string;
  body_html: string | null;
  attachments: { id: string; filename: string }[];
};

export type ShareList = {
  items: { grantee: string; name: string; permission_label: string }[];
  grantees: Option[];
  permissions: Option[];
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

export type SearchHit = {
  document: { id: string; title: string; date: string | null };
  page: number;
  chunk: string;
  boxes: Box[];
  snippet: string;
  marks: [number, number][];
  reasons: string[];
};

export type SearchPage = {
  hits: SearchHit[];
  next_cursor: string | null;
  facets: { kinds: Option[]; tags: Option[]; years: Option[] };
};

export type AskSource = {
  n: number;
  document: string;
  title: string;
  page: number;
  chunk: string;
  snippet: string;
  boxes: Box[];
};

export type AskEvent =
  | { type: 'citations'; results: AskSource[] }
  | { type: 'delta'; text: string }
  | { type: 'cite'; n: number; document: string; page: number; boxes: Box[] }
  | { type: 'done' }
  | { type: 'error'; code: string; message?: string };

export type Status = {
  counts: { stage_label: string; state_label: string; count: number }[];
  failures: { document_id: string | null; title: string; error_label: string }[];
  waiting: { label: string; count: number }[];
};

type Source = { id: string; name: string; kind: string; last_scan_at: string | null };

export type SourceList = { items: Source[] };

export type GuestDocument = {
  title: string;
  allow_download: boolean;
  pages: PageInfo[];
};
