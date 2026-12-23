const POLICY = "default-src 'none'; img-src data:; style-src 'unsafe-inline'";

/**
 * A document for `<iframe sandbox srcdoc>`: HTML that came from a file is shown with no script,
 * no access to this page and nothing fetched from anywhere.
 */
export function sandboxDocument(body: string): string {
  return `<!doctype html><html><head><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="${POLICY}"><style>body{font-family:system-ui,sans-serif;overflow-wrap:anywhere;color:#111;background:#fff;margin:1rem}img{max-width:100%}pre{white-space:pre-wrap}</style></head><body>${body}</body></html>`;
}
