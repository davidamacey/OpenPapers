// The files PDF.js fetches while it draws, served by this app (plan section 13). Run before dev
// and build.
import { cpSync } from 'node:fs';

for (const folder of ['cmaps', 'standard_fonts', 'wasm', 'iccs']) {
  cpSync(`node_modules/pdfjs-dist/${folder}`, `static/pdfjs/${folder}`, { recursive: true });
}
