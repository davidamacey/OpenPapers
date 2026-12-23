import type { Refusal } from '#lib/api/types.ts';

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

export type UploadFields = { visibility: string; tags: string[]; keepBoth: boolean };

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

export function uploadFile(
  file: File,
  fields: UploadFields,
  progress: (share: number) => void,
  request: () => UploadRequest = () => new XMLHttpRequest() as unknown as UploadRequest
): Promise<UploadResult> {
  const body = new FormData();
  body.set('visibility', fields.visibility);
  for (const tag of fields.tags) body.append('tag', tag);
  if (fields.keepBoth) body.set('keep_both', 'true');
  // Last, so a streaming reader has the choices before the bytes.
  body.set('file', file);

  return new Promise((done) => {
    const xhr = request();
    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable && event.total > 0) progress(event.loaded / event.total);
    };
    xhr.onload = () => done(read(xhr.status, xhr.responseText));
    xhr.onerror = () => done({ outcome: 'failed', message: FAILED });
    xhr.open('POST', '/v1/uploads');
    xhr.send(body);
  });
}
