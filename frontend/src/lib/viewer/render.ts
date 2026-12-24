import MarkdownIt from 'markdown-it';

// Each grammar is its own chunk, loaded when a file needs it. Importing all of `shiki` would
// ship every language it knows.
const CODE = {
  css: () => import('shiki/langs/css.mjs'),
  js: () => import('shiki/langs/javascript.mjs'),
  json: () => import('shiki/langs/json.mjs'),
  py: () => import('shiki/langs/python.mjs'),
  rs: () => import('shiki/langs/rust.mjs'),
  sh: () => import('shiki/langs/shellscript.mjs'),
  sql: () => import('shiki/langs/sql.mjs'),
  toml: () => import('shiki/langs/toml.mjs'),
  ts: () => import('shiki/langs/typescript.mjs'),
  yaml: () => import('shiki/langs/yaml.mjs'),
  yml: () => import('shiki/langs/yaml.mjs')
};

const isCode = (extension: string): extension is keyof typeof CODE =>
  Object.hasOwn(CODE, extension);

/** A text file as HTML for the sandbox, or null when it is shown as plain text. */
export async function renderText(text: string, filename: string): Promise<string | null> {
  const extension = filename.split('.').pop()?.toLowerCase() ?? '';
  if (extension === 'md' || extension === 'markdown') {
    // No raw HTML, and no pictures from elsewhere.
    return new MarkdownIt({ html: false }).disable('image').render(text);
  }
  if (!isCode(extension)) return null;
  // Loaded only for code. The JavaScript engine needs no `wasm-unsafe-eval`.
  const [{ createHighlighterCore }, { createJavaScriptRegexEngine }, grammar] = await Promise.all([
    import('shiki/core'),
    import('shiki/engine/javascript'),
    CODE[extension]()
  ]);
  const highlighter = await createHighlighterCore({
    themes: [import('shiki/themes/github-light.mjs')],
    langs: [grammar.default],
    engine: createJavaScriptRegexEngine()
  });
  try {
    const lang = highlighter.getLoadedLanguages()[0]!;
    return highlighter.codeToHtml(text, { lang, theme: 'github-light' });
  } finally {
    highlighter.dispose();
  }
}
