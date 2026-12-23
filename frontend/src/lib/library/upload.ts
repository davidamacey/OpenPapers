import type { Refusal, Visibility } from '#lib/api/types.ts';

/** The part of `XMLHttpRequest` used here; `fetch` cannot report how much has been sent. */
export type UploadRequest = {
  upload: {
    onprogress:
      ((event: { lengthComputable: boolean; loaded: number; total: number }) => void) | null;
  };
  onload: (() => void) | null;
  onerror: (() => void) | null;
  status: number;
  responseText: string;
  open(method: string, url: string): void;
  setRequestHeader(name: string, value: string): void;
  send(body: FormData): void;
};

/** An empty visibility leaves the choice to the server's default. */
export type UploadFields = { visibility: Visibility | ''; keepBoth: boolean; tags?: string[] };

type Existing = { id: string; title?: string };

export type UploadResult =
  | { outcome: 'accepted'; document: Existing }
  | { outcome: 'duplicate'; message: string; document: Existing }
  | { outcome: 'failed'; message: string };

const FAILED = 'The upload did not work.';

function read(status: number, text: string): UploadResult {
  let body: (Partial<Refusal> & { document?: Existing }) | null = null;
  try {
    body = JSON.parse(text);
  } catch {
    // Not JSON: a proxy's page, say. The fallback below says enough.
  }
  if (status === 202 && body?.document) return { outcome: 'accepted', document: body.document };
  const message = body?.message ?? FAILED;
  if (status === 409 && body?.document) {
    return { outcome: 'duplicate', message, document: body.document };
  }
  return { outcome: 'failed', message };
}

const browserRequest = () => new XMLHttpRequest() as unknown as UploadRequest;

function send(
  url: string,
  file: File,
  progress: (share: number) => void,
  request: () => UploadRequest
): Promise<UploadResult> {
  const body = new FormData();
  body.set('file', file);

  return new Promise((done) => {
    const xhr = request();
    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable && event.total > 0) progress(event.loaded / event.total);
    };
    xhr.onload = () => done(read(xhr.status, xhr.responseText));
    xhr.onerror = () => done({ outcome: 'failed', message: FAILED });
    xhr.open('POST', url);
    xhr.send(body);
  });
}

export function uploadFile(
  file: File,
  fields: UploadFields,
  progress: (share: number) => void,
  request: () => UploadRequest = browserRequest
): Promise<UploadResult> {
  const query = new URLSearchParams();
  if (fields.visibility) query.set('visibility', fields.visibility);
  if (fields.keepBoth) query.set('keep_both', 'true');
  for (const tag of fields.tags ?? []) query.append('tag', tag);
  const url = query.size ? `/v1/uploads?${query}` : '/v1/uploads';
  return send(url, file, progress, request);
}

/** A new content for a document the visitor may edit. */
export function uploadVersion(
  documentId: string,
  file: File,
  progress: (share: number) => void,
  request: () => UploadRequest = browserRequest
): Promise<UploadResult> {
  return send(`/v1/documents/${documentId}/versions`, file, progress, request);
}
