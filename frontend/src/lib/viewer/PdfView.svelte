<!--
  PDF.js's own viewer components on the view PDF, after examples/components/simpleviewer.mjs of
  pdfjs-dist 6.5.438. Safety (plan section 13): no scripting manager, XFA off, annotation editing
  off, forms not rendered.
-->
<script lang="ts">
  import type { EventBus, PDFViewer } from 'pdfjs-dist/web/pdf_viewer.mjs';
  import workerUrl from 'pdfjs-dist/build/pdf.worker.min.mjs?url';
  import 'pdfjs-dist/web/pdf_viewer.css';
  import { untrack } from 'svelte';
  import { boxStyle, rotateBox, type Box, type Rotation } from './boxes';

  /**
   * PDF.js reads `window` as it loads, so it may only be imported in the browser. The viewer
   * components take the library from `globalThis`, which the first import sets.
   */
  async function load() {
    const pdfjs = await import('pdfjs-dist');
    pdfjs.GlobalWorkerOptions.workerSrc = workerUrl;
    return { pdfjs, components: await import('pdfjs-dist/web/pdf_viewer.mjs') };
  }

  let {
    url,
    zoom,
    rotation,
    boxes,
    page = $bindable(1)
  }: {
    url: string;
    zoom: number;
    rotation: Rotation;
    boxes: Map<number, Box[]>;
    page: number;
  } = $props();

  let viewer = $state.raw<PDFViewer>();
  let bus: EventBus | undefined;
  let ready = $state(false);
  let failed = $state(false);
  let query = $state('');

  /** Boxes are in percent of the page element, so they hold at every zoom. */
  function draw(n: number, element: HTMLElement): void {
    element.querySelectorAll('.cited').forEach((old) => old.remove());
    for (const box of boxes.get(n) ?? []) {
      const mark = window.document.createElement('span');
      mark.className = 'cited';
      mark.style.cssText = boxStyle(rotateBox(box, rotation));
      element.append(mark);
    }
  }

  function open(container: HTMLDivElement) {
    // Read here: what an attachment reads after an `await` does not rebuild it.
    const source = url;
    // Not a dependency: turning a page must not build the viewer again.
    const first = untrack(() => page);
    let gone = false;
    let close = () => {};
    load().then(
      (library) => {
        if (!gone) close = build(container, library, source, first);
      },
      () => (failed = true)
    );
    return () => {
      gone = true;
      ready = false;
      viewer = undefined;
      close();
    };
  }

  function build(
    container: HTMLDivElement,
    { pdfjs, components }: Awaited<ReturnType<typeof load>>,
    source: string,
    first: number
  ) {
    const { EventBus, PDFFindController, PDFLinkService, PDFViewer } = components;
    const eventBus = new EventBus();
    const linkService = new PDFLinkService({ eventBus });
    const findController = new PDFFindController({ eventBus, linkService });
    const made = new PDFViewer({
      container,
      eventBus,
      linkService,
      findController,
      removePageBorders: true,
      annotationMode: pdfjs.AnnotationMode.ENABLE,
      annotationEditorMode: pdfjs.AnnotationEditorType.DISABLE
    });
    linkService.setViewer(made);
    eventBus.on('pagesinit', () => {
      made.currentScaleValue = 'page-width';
      made.currentPageNumber = Math.min(first, made.pagesCount);
      ready = true;
    });
    eventBus.on('pagechanging', (event: { pageNumber: number }) => (page = event.pageNumber));
    eventBus.on('pagerendered', (event: { pageNumber: number; source: { div: HTMLElement } }) =>
      draw(event.pageNumber, event.source.div)
    );
    const task = pdfjs.getDocument({
      url: source,
      enableXfa: false,
      // Copied from the package by scripts/copy-pdfjs.js, so nothing comes from elsewhere.
      cMapUrl: '/pdfjs/cmaps/',
      standardFontDataUrl: '/pdfjs/standard_fonts/',
      wasmUrl: '/pdfjs/wasm/',
      iccUrl: '/pdfjs/iccs/'
    });
    task.promise.then(
      (document) => {
        made.setDocument(document);
        linkService.setDocument(document, null);
      },
      () => (failed = true)
    );
    bus = eventBus;
    viewer = made;
    return () => void task.destroy();
  }

  function find(again: boolean, previous = false): void {
    bus?.dispatch('find', {
      source: null,
      type: again ? 'again' : '',
      query,
      highlightAll: true,
      findPrevious: previous
    });
  }

  $effect(() => {
    if (ready && viewer && viewer.currentPageNumber !== page) viewer.currentPageNumber = page;
  });

  $effect(() => {
    if (!ready || !viewer) return;
    viewer.pagesRotation = rotation;
  });

  $effect(() => {
    if (!ready || !viewer) return;
    viewer.currentScaleValue = 'page-width';
    if (zoom !== 1) viewer.currentScale *= zoom;
  });
</script>

<div class="pdf">
  <form
    class="row"
    role="search"
    onsubmit={(event) => {
      event.preventDefault();
      find(true);
    }}
  >
    <label class="visually-hidden" for="find">Find in this document</label>
    <input
      id="find"
      type="search"
      bind:value={query}
      oninput={() => find(false)}
      placeholder="Find"
    />
    <button class="chip" type="button" onclick={() => find(true, true)}>Previous</button>
    <button class="chip">Next</button>
  </form>
  {#if failed}<p class="notice panel problem" role="alert">The PDF did not load.</p>{/if}
  <div class="frame">
    <!-- PDF.js requires its container to be absolutely positioned. -->
    <div class="container" {@attach open}>
      <div class="pdfViewer"></div>
    </div>
  </div>
</div>

<style>
  .pdf {
    min-width: 0;
  }

  .frame {
    position: relative;
    height: 75vh;
  }

  .container {
    position: absolute;
    inset: 0;
    overflow: auto;
  }

  form {
    margin-bottom: 0.5rem;
  }

  input {
    min-height: 2.75rem;
    padding: 0 0.85rem;
    background: var(--glass-strong);
    border: 1px solid var(--edge);
    border-radius: 999px;
    color: var(--text);
    font: inherit;
  }

  .pdf :global(.cited) {
    position: absolute;
    z-index: 2;
    background: rgb(255 214 0 / 32%);
    outline: 1px solid rgb(180 130 0 / 80%);
    pointer-events: none;
  }
</style>
