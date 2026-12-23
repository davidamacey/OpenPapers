// The boxes of the PDF.js text layer on the first page of each file, in PDF user space, as JSON:
// {"<path>": [[x0, y0, x1, y1], ...]}. Used by engine_vs_pypdfium.py.
//
// usage: node pdfjs_boxes.mjs <pdfjs-dist folder> <pdf>...
// https://mozilla.github.io/pdf.js/api/draft/module-pdfjsLib-PDFPageProxy.html#getTextContent

import { readFile } from 'node:fs/promises';
import { join } from 'node:path';
import process from 'node:process';
import { pathToFileURL } from 'node:url';

const [library, ...files] = process.argv.slice(2);
const { getDocument } = await import(pathToFileURL(join(library, 'legacy/build/pdf.mjs')).href);

// An item's height is its font size and its origin lies on the baseline: take a quarter below it
// and nine tenths above, the usual descender and ascender of a text face.
function box({ transform, width, height }) {
  const [a, b, c, d, x, y] = transform;
  const along = Math.hypot(a, b) || 1;
  const up = Math.hypot(c, d) || 1;
  const corners = [-0.25, 0.9].flatMap((rise) => {
    const left = [x + (c / up) * height * rise, y + (d / up) * height * rise];
    return [left, [left[0] + (a / along) * width, left[1] + (b / along) * width]];
  });
  const xs = corners.map((corner) => corner[0]);
  const ys = corners.map((corner) => corner[1]);
  return [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)];
}

const found = {};
for (const file of files) {
  const task = getDocument({ data: new Uint8Array(await readFile(file)), isEvalSupported: false });
  const document = await task.promise;
  const content = await (await document.getPage(1)).getTextContent();
  found[file] = content.items.filter((item) => item.str?.trim()).map(box);
  await task.destroy();
}
process.stdout.write(JSON.stringify(found));
