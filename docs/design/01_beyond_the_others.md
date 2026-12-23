# Plan: beyond the others (what makes OpenPapers better, and what it must not lack)

Written 2026-12-23. Planning pass only: no file changed but this one, no container started, nothing installed. Marks as
in `00_plan.md`: **[R]** recommendation, **[D]** owner decision, **UNVERIFIED** with who checks. Outside facts carry a
source key from §12, all read 2026-12-23; local facts name the file read the same day. Addresses are placeholders
(`*.home.example`), no person is named.

**Owner's asks folded in (2026-12-23, paraphrased).** (1) Build features other apps lack, and make ours better. (2)
The app must make a person's documents useful: recall, chat, RAG, OCR, review, an AI assistant. (3) OpenPapers is the
documents counterpart of OpenTranscribe and is built to connect with it. (4) Processing uses proper AI models running
**locally**: local is the default for every processing-time AI task, served by OpenProcessor or the suite's existing
local LLM service; OpenProcessor's Rust engines are used when they ship, the original models until then. (5) Later,
not now: a suite-level orchestration that links photos, documents and transcripts; for now only keep the seams ready.
First priority stays: every Open-series app working on its own.

**What this plan does not change.** Phase 1's lanes and files (`00_plan.md` §23) are untouched. New work goes into
phase 2 (additions to cards I, L, O2, T, X), a new **phase 2b** (seven lanes, §10.2), phase 3 (two small additions),
and phase 4. Corrections this research makes to `00_plan.md` are listed in §11 for the coordinator to apply.

## 0. The short answer

**Where the market is (2026-12).** Cited chat, hybrid search, custom fields, date calendars and workflows are now
common among self-hosted document apps: Paperless-ngx has had built-in RAG chat since 3.0.0 [s1], and paperless-ai 4.x
is a full archive with a deadline calendar and workflows [s24] [s27] [s28]. What nobody in the household space ships:
**answers whose every claim opens the page with the exact region highlighted, across the whole library and every
format**. Paperless-ngx cites document id and title only [s2], paperless-ai snippets carry no page or box [s26],
Nextcloud cites one source per file [s35], Google Drive cites files [s49]. Adobe Acrobat comes closest, inside
a chosen set of at most 100 files in a cloud "Space" [s66] [s67] [s68]; Kotaemon and RAGFlow highlight in a PDF viewer
but are generic RAG tools, not household archives [s44] [s45].

**Top five differentiators to build** (ranked by household value over cost, §6):

1. **Cited facts you can trust** (B1): policy numbers, amounts, expiry and due dates extracted **locally**, each value
   one click from its rectangle on the page, confirmed or corrected in a review queue.

2. **Due and renewals** (B2): what expires, renews or is due, from those cited facts, as an in-app list, a LAN iCal feed
   and self-hosted push, each item opening the line on the page that says so.

3. **Verifiable answers** (B3): every answer sentence must carry a citation, and every number or date in it must appear
   in the cited passage, or it is marked "not backed by your documents".

4. **A receipt for every Ask** (B4): exactly what left the house, with identifiers masked before sending.
5. **Packs** (B5): a tax year, an executor binder or an insurance claim as one PDF with an index, bookmarks, a facts
   table with page references and a "missing" checklist.

**Top five gaps to close** (§2): reminders and notifications; typed fields (covered by facts); phone capture; bulk edit
and saved views; multi-language OCR and search (if the family needs it, OD5).

## 1. Where we are already ahead (claims of `00_plan.md` checked against the research)

| Claimed edge (00_plan) | What the research found | Verdict |
| --- | --- | --- |
| **Region-exact citations through one view-PDF coordinate system** (§5, §12.4, §13): every format, scans included, cites (page, rectangle) | Paperless-ngx chat: document id and title, at most 5, after the answer [s2]. paperless-ai: snippet, no page or box field [s25] [s26]. Nextcloud Context Chat: one source per file, no page [s35]. Google Drive: file chips, and Google warns it may miss or invent a source [s49] [s50]. OneDrive Copilot: granularity not stated [s61]. Dropbox Dash: not stated [s72]. **Adobe**: clicking a source jumps to and highlights the source content; PDF Spaces cite title, section and page; 10 files per chat, 100 per Space, handwriting excluded [s66] [s67] [s68]. Kotaemon, RAGFlow: PDF highlights [s44] [s45] | **Confirmed against every household app and Google/Microsoft/Nextcloud; matched in kind by Adobe (cloud, paid, chosen files) and generic RAG tools.** Claim: "every claim opens the page with the region drawn, across the whole library, for every format, self-hosted". Not "the only app that highlights". Precision is measured (§8 M1-M2) |
| **Permission filtering inside the query** (§12.3) | Paperless-ngx chat is limited to the user's permitted documents [s10]. paperless-ai chat is scoped to the user's libraries, with access-check bugs fixed in 4.10.0 [s24]. Nextcloud keeps a per-user access list in its vector store but ignores File Access Control rules [s36] [s34] | **Matched by Paperless-ngx; overstated if claimed unique.** What stays ours: one `doc_reader` join for search, Ask, pages, files and the suite feed, proved by a leak test (§22.1 db tier). The `00_plan.md` §4 line on Nextcloud needs the narrower wording (§11) |
| **Cross-suite search and chat with the same deep links** (§16, §17) | No competitor has a suite. Nextcloud Assistant works across Nextcloud apps, file-level [s38] | **Confirmed by construction.** It is integration value, not a market feature. It is also the seam for later suite linking (§7) |
| **In-place libraries, read-only** (D2, phase 2 I) | Nextcloud indexes its own storage in place. Paperless-ngx consumes from a consume folder into its own store [s3] | **Matched by Nextcloud.** Ours: read-only in place plus page-anchored chunks |
| **Links: mandatory expiry, passphrase, max uses, revoked when visibility narrows** (§15.1) | Paperless-ngx share links: optional expiry, **no password** [s7]. Papra: password, expiry, disable [s13]. Docspell: mandatory end date, optional password [s19]. Google: expiry only for work/school, no password [s51]. iCloud: neither [s60]. OneDrive: both on Personal and Family [s63]. Revocation on narrowing: found nowhere (UNVERIFIED negative) | **Confirmed, narrow edge.** Revocation on narrowing is the unique part |
| **"What leaves the house"** (§12.5): passages only, never `sensitive`, nothing at processing | paperless-ai sends passages, and whole documents when the context budget allows [s25]. paperless-gpt sends page images or whole PDFs to its OCR provider [s32]. Paperless-ngx AI and remote OCR are opt-in [s4]. OpenTranscribe masks PII before remote LLMs (`backend/app/services/redaction/llm_guard.py`) | **Confirmed and strong.** B4 makes it visible for each Ask, and adds masking before anything is sent |
| **Viewer before processing ends** (§10.1) | Not documented by any competitor read (UNVERIFIED negative) | **Unproven until measured** (§8 M4) |
| **Rust engine speed** (§11) | Spike: geometry 3.57× pypdfium2, but page images 0.46× (`spike_results.md`) | **Overstated for images until lane E's fix lands.** Not a user-facing claim anyway |
| **Claude citations mapped to element boxes** (§12.4) | OpenTranscribe builds citations from the retrieval list, not from model output (`backend/app/services/chat/`). Paperless appends source documents [s2] | **Confirmed.** Per-claim grounding by the model, mapped to boxes, is stronger than listing what was retrieved |

## 2. Gaps: what others have that we lack

| # | Feature | Who has it (source) | Household value | Cost | Phase, lane |
| --- | --- | --- | --- | --- | --- |
| G1 | **Reminders, due dates, notifications** | Docspell due items plus e-mail/Matrix/Gotify [s18]; Paperless-ngx scheduled workflows offset from a date field, e-mail or webhook [s3]; paperless-ai iCal deadline calendar and ntfy/Gotify [s27] [s28]; Suchi date calendar [s42]; Nextcloud manual file reminders [s39] | very high | M | 2b R (B2) |
| G2 | **Typed custom fields** (money, date, number) | Paperless-ngx (plus 3.6.0 OCR Templates: fixed page zones fill fields) [s3] [s6]; Papra custom properties [s13]; Docspell [s17]; paperless-ai and paperless-gpt fill them with an LLM [s31] [s32] | high | M | 2b F (B1 facts, with manual entry) |
| G3 | **Saved views and dashboard** | Paperless-ngx [s3]; Papra [s13]; Docspell bookmarks and dashboards [s17] | medium | S | 2b V (saved queries) + W2 |
| G4 | **Workflows and triggers** beyond tag rules | Paperless-ngx (consumption, added, updated, scheduled, manual → assign, e-mail, webhook, …) [s3]; paperless-ai node canvas [s24]; Mayan state machines [s22] | medium | L | 4 [R]: tag rules (T) plus reminders (R) cover the household cases; no workflow engine before v1 |
| G5 | **Phone capture** | Papra mobile app (release 1.1.1, uses a document-scanner plugin) [s12] [s15] (its README still says "maybe one day": UNVERIFIED which is current, lane M checks); Google Drive scan [s52]; Apple Notes/Files [s57]; Adobe Scan [s70]; Nextcloud iOS [s40] | high | S (PWA), L (native) | 2b W2 PWA (B12); 4 native |
| G6 | **Bulk edit** | Paperless-ngx [s3]; Docspell [s17] | medium | S | 2b K |
| G7 | **Page edit** (rotate, delete, split, merge, reorder) | Paperless-ngx [s3] | medium | M | 4 (always as a new version; the original stays) |
| G8 | **Barcode/ASN splitting** | Paperless-ngx [s4] | low for a household | M | 4 |
| G9 | **Multi-language OCR and search** | Tesseract languages everywhere; paperless-ai PP-OCRv6 for 46 Latin-script languages plus local multilingual embeddings [s30] [s25] | depends on the family (OD5) | S-M | 2b F/V if OD5 says yes |
| G10 | **Handwriting** | Nextcloud Assistant reads handwritten notes from photos [s38]; Apple Notes search finds handwriting [s58]; paperless-gpt through Google Document AI (cloud) [s32] | medium | L | 4, local only (OD6) |
| G11 | **"More like this"** | Paperless-ngx `more_like_id` [s3] | medium | S | 2b V |
| G12 | **Document summary** | Acrobat overview and key terms [s69]; Gemini in Drive [s48]; OpenTranscribe summaries | high | S-M | 2b V (B6 brief; local at upload, OD4) |
| G13 | **Export selection as ZIP** | Paperless-ngx bundles [s3]; OpenTranscribe bulk ZIP | medium | S | 2b K |
| G14 | **Comments and annotations** | OpenTranscribe comments; Acrobat | low-medium | M | 4 (with EmbedPDF trial, `00_plan.md` §1) |
| G15 | **Encryption at rest** | Papra AES-256-GCM [s16]; Paperless-ngx removed its own in 3.0 [s1] | low (NAS RAID, LAN only) | M | 4 [R]: not before v1 |
| G16 | **Correspondent / document type** | Paperless-ngx [s3] | medium | S | 2b F: `provider` fact plus tags |

Already in the plan, so not gaps: e-mail intake (phase 2 I), duplicates warned (T), versions and trash (L), hybrid
search (S), OIDC-class sign-in (gate, phase 3), Office conversion (Gotenberg).

## 3. OpenTranscribe parity (OpenPapers is its documents counterpart)

Read (repo `/mnt/nvm/repos/transcribe-app`; `/mnt/nvm/repos/OpenTranscribe` does not exist): `README.md`,
`CLAUDE.md`, `engine/README.md`; `docs-site/docs/user-guide/{ai-summarization,chatting-with-transcripts,
search-and-filters,speaker-management,exporting-transcripts,tags,collections,notifications-and-about,watch-sources}.md`;
`docs-site/docs/features/{llm-integration,privacy-controls,rag-chat,content-redaction}.md`;
`docs-site/docs/configuration/environment-variables.md` (LLM rows); `backend/app/core/default_prompts.py`,
`services/summaries/{summary_envelope,llm_summarization}.py`, `services/redaction/llm_guard.py`,
`services/chat/reranker.py`, `services/ingest_artifacts/CLAUDE.md`, `tasks/transcription/downstream.py`;
`frontend/src/lib/fileDetail/deepLinks.ts`, `lib/utils/chatMarkdown.ts`.

| OpenTranscribe feature | Document counterpart in OpenPapers | Where |
| --- | --- | --- |
| Structured summary: BLUF, brief, topics with key points, action items (owner, due date, priority), decisions (`default_prompts.py`, `schemas/summary.py`) | **Document brief**: one-line BLUF, key points, dates and amounts (from facts), action items ("renew by", "pay by"); every bullet cited to page and region | 2b V (B6) |
| Summary runs after transcription when switched on, or on demand (`downstream.py`) | `brief` stage after `embed`, **local LLM only**; on demand otherwise (OD4) | 2b V |
| Chat over one or many transcripts, scoped by collection, tag or speaker; projects with standing instructions | Ask this document / Ask across (phase 1); scope by tag, owner, date, pack, key (a VIN, a policy number); saved "smart questions" | P1 S; 2b V |
| Citations built from the retrieval list; deep link `?t=seconds` | Claude's own per-claim citations mapped to element boxes; deep link `?page=&hl=` or `&region=` | P1 (ahead) |
| Hybrid search, RRF, cross-encoder rerank (`reranker.py`) | Hybrid and RRF (phase 1); rerank behind a seam, on only if the relevance set shows a gain (§4) | P1; 2b V |
| Speaker review queue: voice sample, Accept (A), Skip (S), Assign | **Review queue**: suggested facts, low-confidence OCR lines, suggested tags and visibility for new documents; keys A/S/E | 2b Q (B7) |
| Edit segment text with word realignment | **OCR line correction**: edit a line's text; its box stays; the chunk is re-embedded | 2b Q (B11) |
| Low-confidence marks (dot under 0.7, underline under 0.5) | "Show uncertain text" overlay from OCR recognition scores | 2b Q (needs O2 to keep scores) |
| Tags: merge, share, near-duplicate; LLM tag suggestions auto-applied above 0.75 | Tag rules (T); local-LLM suggestions **only ever suggested, never applied without a person** [R] | 2 T; 2b Q |
| Collections with a default prompt | **Packs** (B5) and saved views | 2b K, V |
| No-LLM facts, digest and keyphrases (`ingest_artifacts`) | Rule-based facts first (B1): the same "no LLM first" idea | 2b F |
| Search: Smart/Exact, `speaker:` operator, facets, did-you-mean | Quoted phrases (phase 1); operators `tag:`, `owner:`, `type:`, `year:`, `key:`; did-you-mean in phase 4 | 2b V; 4 |
| Exports TXT, JSON, MD, DOCX, PDF with numbered lines, bulk ZIP | Text export (Markdown with page markers), pack PDF, ZIP of a selection | 2b K |
| Comments | Page and region comments | 4 |
| Notification bell | In-app notifications: due items, processing failures, review items waiting | 2b R |
| PII masking before remote LLMs (`llm_guard.py`, `egress_policy.py`) | Mask identifiers in passages before Ask sends them (OD3) | 2b V (B4) |
| Prompt library, content types | Smart-question library (templates, no personal data in the repo) | 2b V |
| Watch sources | Library folders, scanner folder, IMAP | 2 I |
| Redaction (PII, audio masking) | Redaction | 4 (`00_plan.md` §1) |
| Rust engine `ot-engine` for ASR, diarization, embeddings, rerank (`engine/README.md`) | `papers-engine` for store, sniff, geometry, images, mail, scan; models served by OpenProcessor (§4) | P1 E |

## 4. Engines: local models, the Rust path, and the seam

**Rule [R]:** every processing-time AI task runs locally (owner, 2026-12-23). Claude Haiku stays only where D7 allows
it: interactive Ask with passages, pressed by a person. Wherever this plan would still send text out, it is marked [D].
If a local service is down, the work waits (`waiting_gpu` / `waiting_llm`); it **never falls back to a cloud model**.

### 4.1 What serves each task

Read: OpenProcessor `CLAUDE.md`, `README.md`, `docs/OCR.md`, `docs/design/v080_rust/{00_plan,01_lane_cards}.md`,
`docs/design/v070_rebuild/{10,14,17,18}*.md`, `src/routers/{ocr,embed,analyze,_access,v1}.py`,
`src/domain/access.py`, `src/services/engine_inference.py`, `src/domain/frame_engine_wire.py`,
`src/clients/model_residency.py`, `src/core/upload_limits.py`, `docker-compose.yml`, `native/Cargo.toml`,
`examples/{embedding,vlm,formats}/*.tsv`. Hearth: `hearth/registry.yaml`, `docs/HEARTH_SERVING.md`,
`docs/HEARTH.md`, `docs/design/hearth_lanes/review_findings.md`.

| Task | Serves it now | Ships later (plan, status) | Interim path | Seam in OpenPapers |
| --- | --- | --- | --- | --- |
| OCR, printed | Tesseract inside OCRmyPDF (phase 1); OpenProcessor `POST /ocr/predict`, PP-OCRv6: Python route, Rust frame engine for pre/post, Triton TensorRT for the model (`engine_inference.py`) | `ppocr_rs` in OpenProcessor's v0.8.0 Rust plan §9.1, its phase 4; plan status "open, plan only; nothing built", no date (`v080_rust/00_plan.md` l.413-425). **The HTTP route stays**: FastAPI keeps the routes and the model forward moves into Rust (§2 l.58-72) | `/ocr/predict` as is (phase 2 O2) | OCRmyPDF plugin over the `/ocr/predict` contract; a contract test pins its shape, so the Rust swap needs **no change here** |
| OCR, handwriting | Nothing local: PP-OCRv6 does not claim it (`docs/OCR.md`); PP-OCRv5 claims Chinese and English handwriting only [s75] | None planned (PaddleOCR-VL appears only in research rows) | Phase 4 (OD6): OpenProcessor's detector boxes plus a local vision LLM reading each line crop, so lines keep their boxes | `HandwritingBackend` in `clients/backends.py` (phase 4) |
| Layout, tables, headings | Hearth's Docling (GPU 0, `00_plan.md` D6); no layout route in OpenProcessor | Nothing in OpenProcessor's plan. Possible later: a YOLO layout model uploaded and served by `/detect?model_name=` (`models_export.py:92-125`; UNVERIFIED for layout) | Docling; the engine's lines as fallback (phase 1) | `clients/docling.py` (phase 1) behind `LayoutBackend` |
| Text embeddings | fastembed `bge-small-en-v1.5` on the CPU inside the worker and API (phase 1) | OpenProcessor `/embed/text` is a CLIP-style text encoder, 32 tokens (PE-Core): **unsuitable for passages**. OpenTranscribe's `ot-engine` embeds in Rust, but is internal to that app (an API for other apps: UNVERIFIED, relay asks) | fastembed (CPU) | `Embedder` protocol (`fastembed` \| `http`); a model change re-embeds through `embed_model` (§9) |
| Rerank | Off (`00_plan.md` §12.3) | None in OpenProcessor; OpenTranscribe reranks in Python (`reranker.py`) | fastembed's CPU cross-encoder on the top 20, only if the relevance set gains (UNVERIFIED API name `TextCrossEncoder`; lane V reads the fastembed docs at its pin) | `Reranker` protocol (`off` \| `fastembed` \| `http`) |
| Receipt/bill/policy fields (KIE) | None in OpenProcessor (no KIE route) | None planned | **Rules over the engine's word geometry** (B1); optional local LLM proposing values that must be found on the page (§4.3) | `FactExtractor` protocol (`rules` \| `local_llm`) |
| Summaries, classification suggestions | None today | — | Local LLM through Hearth's llama-swap (§4.3), off until the owner turns local chat on | `LocalLlm` protocol |
| Photo-of-document visual search | OpenProcessor `/embed/image` (PE-Core, 1024-d, scope `inference`) | PE in Rust: OpenProcessor plan phase 3 | Not used before phase 4 | `ImageEmbedder` (phase 4) |
| Barcodes, QR | Not served by OpenProcessor | — | Phase 4 (G8): a maintained barcode library in the engine (candidates `rxing` or zxing-cpp; licence and version UNVERIFIED, lane checks) | engine command `barcodes` |
| Geometry, rendering, phash, text signatures | `papers-engine` (Rust, ours; phase 1) | Minhash text signatures added to `analyze` (phase 2 T, §10.1) | — | engine CLI (`00_plan.md` §11.2) |

### 4.2 OpenProcessor facts that change phase 2's O2 card

- `inference` alone opens `/ocr/predict` (`src/routers/_access.py:385-389`): `00_plan.md` §10.3's UNVERIFIED is closed.
- Boxes are **lines only, never words** (`src/routers/ocr.py`): the plan's proportional word split stays. This answers
  relay question 4.
- Defaults drop lines with `rec_score < 0.8` or `det_score < 0.5`. Documents need `min_rec_score` about 0.3. Keep
  every line's score for the review queue (B7).
- **At most 128 lines per image, short side raised to 736, long side capped at 1920, no tiling**
  (`engine_inference.py:82-83`, `frame_engine_wire.py:757`). A dense 300-dpi Letter page (2550 × 3300) is shrunk to
  about 175 dpi and loses lines past 128. **The plugin must tile each page** into overlapping horizontal bands (about
  1000 px tall at 300 dpi, 64 px overlap), call once per band, map the boxes back, and drop duplicate lines in the
  overlap (same text, IoU ≥ 0.5). This goes in the red-first list.
- `/ocr/batch` returns no boxes: never use it. No PDF input: the plugin sends page images. Files over 50 MB answer 413.
- The dictionary is Chinese, Japanese, Korean, English and symbols (18,708 characters). Accented Latin text is
  UNVERIFIED. Until the O2 fixtures show otherwise, documents in other languages go to Tesseract with the right
  language pack (OD5).
- Triton uses explicit model control with a 300 s idle unload (`model_residency.py`): the first call after a quiet
  spell is slow. The client gives the first band 60 s, then 15 s per band.
- OpenProcessor has no gpu-lease integration, only an opt-in arbiter that stops containers
  (`docker-compose.gpu-arbiter.yml`). OpenPapers keeps the §10.3 check and treats a 503 as `waiting_gpu`.
- OpenProcessor's optional VLM service (vLLM on its own port) has **no API key** in compose: OpenPapers never calls it.

### 4.3 The local LLM path (one for the suite, not a new one)

- **What exists:** Hearth runs `hearth-swap` (llama-swap v285). It proxies OpenAI-compatible `v1/chat/completions`,
  starts a model on the first request, unloads it after a TTL, and places models by a capacity router per GPU pool
  (`docs/HEARTH_SERVING.md`, `docs/design/image_video_chat_plan.md`). Its local chat model (Glimmer GPTQ, GPU 0) is
  `enabled_by: HEARTH_LOCAL_CHAT`, **off unless set; chat then runs on Claude** (`hearth/registry.yaml`). One
  `HEARTH_API_KEY` covers llama-swap and the gateway (`docs/HEARTH.md`).
- **OpenTranscribe** calls any OpenAI-compatible endpoint (`LLM_PROVIDER=vllm`, `VLLM_BASE_URL`, `VLLM_MODEL_NAME`,
  with `LLM_ALLOW_PRIVATE_ENDPOINTS=true` for a local one; `environment-variables.md` l.689-723, 1078-1084). Which
  endpoint it uses on this host is in its git-ignored env: UNVERIFIED, the coordinator asks the OpenTranscribe agent
  over relay. It runs on the CPU for now, and GPUs 1 and 2 are its by default (`review_findings.md` D7).
- **[R] OpenPapers uses the same shape and the same server:** an OpenAI-compatible client (`clients/local_llm.py`,
  httpx, timeouts, no redirects, private endpoints allowed only by setting) pointed at Hearth's llama-swap, with a key
  of its own [D: Hearth issues per-app keys, or OpenPapers shares `HEARTH_API_KEY` as a secret file]. Settings:
  `OPENPAPERS_LOCAL_LLM_URL` (empty = off), `OPENPAPERS_LOCAL_LLM_MODEL`, secret `local_llm_key`.
- **Batch discipline:** a Celery queue `llm` at concurrency 1, paced (`OPENPAPERS_LLM_DOCS_PER_HOUR`, 120), idle
  priority. Before a batch it checks `gpu_lease.py status` for GPU 0, as for Docling. While the URL is empty or the
  model is unloaded and unavailable, stages wait in `waiting_llm`; the rule-based parts (facts, dates) run anyway.
- **Output is never trusted as text:** every value a local model proposes must be found on the page (normalised
  match against the engine's words) to get a box. A value with no box is dropped, not stored (B1).
- **OpenPapers loads no model itself, with two exceptions** that `00_plan.md` already makes: fastembed embeddings and
  (if gained) a CPU cross-encoder. Both are small CPU ONNX models, the same as OpenSuite. Query embedding is on the
  request path, and a network hop to a GPU service would add latency and a failure mode for no gain.

### 4.4 The seam (`backend/openpapers/clients/backends.py`, phase 2 O2)

One module of `typing.Protocol` interfaces and one factory per kind, chosen by settings. Call sites depend only on the
protocol:

```text
OcrBackend      tesseract | openprocessor          OPENPAPERS_OCR_ENGINE (exists, §20)
Embedder        fastembed | http                   OPENPAPERS_EMBED_BACKEND (new; phase-1 embedder becomes the fastembed one)
Reranker        off | fastembed | http             OPENPAPERS_RERANK_BACKEND (new, default off)
LayoutBackend   docling | engine_lines             OPENPAPERS_DOCLING_URL empty = engine_lines (exists)
LocalLlm        off | openai_compatible            OPENPAPERS_LOCAL_LLM_URL empty = off (new)
FactExtractor   rules | rules+local_llm            OPENPAPERS_FACTS_LLM (new, default off)
```

Swapping a backend changes a setting and nothing else. A contract test per backend runs against recorded fixtures (with
provenance). OpenProcessor's Rust swap is invisible here because its HTTP contract stays.

## 5. The AI assistant across the app

Every row cites page and region. Ask rules hold everywhere: passages only, at most `ASK_MAX_CHUNKS`, never `sensitive`,
the asker's `doc_reader` rows only, and a receipt (B4).

| Experience | What the person sees | Runs where | Privacy rule | Phase, lane |
| --- | --- | --- | --- | --- |
| Ask this document | Panel in the viewer; streamed answer; `[n]` chips draw the region | Claude Haiku on press | D7 as is, plus masking (OD3) and a receipt | P1 S; 2b V |
| Ask across documents | `/ask`; verify mode on by default (B3) | Claude Haiku on press | same | P1 S; 2b V |
| Compare over time (B9) | "How did the premium change?": a facts series table (no LLM) and, if asked, a narrated answer cited per year | Facts locally; narration Claude on press | same; passages from at most 8 documents, 2 each | 2b V |
| Document brief (B6) | Top of the Details tab: BLUF, key points, dates, actions; each bullet `[n]` | **Local LLM at upload** when on; else a "Make a brief" button | Local: nothing leaves. On press via Claude: [D] OD4, the same 10-passage cap as Ask | 2b V |
| Facts panel (B1) | Facts tab: kind, value (identifiers masked, tap to reveal), page chip; Confirm / Fix / Reject | Rules locally; optional local LLM | Nothing leaves | 2b F |
| Review queue and family inbox (B7) | `/review`: new documents with suggested tags, visibility and facts; uncertain OCR lines; keys A/S/E | Local | Nothing leaves | 2b Q |
| What's due (B2) | `/due`: this month and the next 90 days; bills, renewals, expiries, warranties; each opens the line | Facts, no LLM | Nothing leaves; push text carries no titles by default | 2b R |
| Find everything about X (B10) | Tap a VIN, policy or account fact → every document with the same key; a search filter `key:` | Facts, no LLM | Nothing leaves | 2b F + V |
| Smart questions | Saved Asks and templates ("what's due this month", "warranties still valid") | Deterministic when facts answer; Claude only when pressed | as Ask | 2b V |
| Hearth chat | "When does the car insurance renew?" in Hearth returns the fact with its deep link | Hearth tool → OpenPapers API | Hearth's chat runs on Claude unless local chat is on: the tool returns facts and passages like Ask (`00_plan.md` §17) | 3 HT addition |

## 6. Beyond the others: the differentiators, ranked

Ranked by household value over cost. Cost: S ≤ 3 lane-days, M ≤ 8, L more. Phase 2b lanes are defined in §10.2.

### B1 Cited facts you can trust — value very high, cost M-L, 2b F (+ Q, W2) — [D] OD1

- **Sees:** a Facts tab per document and a `/facts` table across documents (kind, value, document, date, page chip).
  Every value opens the viewer with its box drawn. Identifiers are masked (`••••1234`) until tapped. States:
  suggested, confirmed, rejected; only confirmed facts feed reminders unless the person opts in.
- **Why others don't:** Paperless-ngx's LLM suggestions do not fill custom fields [s5]; its 3.6.0 OCR Templates fill
  fields from fixed zones set up per template [s6]. paperless-ai and paperless-gpt fill fields with an LLM and keep no
  location [s31] [s32]. Acrobat surfaces contract key terms and dates in the cloud [s69]. No one shows a value's
  rectangle (UNVERIFIED negative).
- **How:** a `facts` stage after `chunk` (queue `cpu`). Recognisers in `backend/openpapers/facts/` run over the
  engine's words and lines (`geometry.json.zst`), so every match already has a box:
  - Dates: `dateparser`, already pinned.
  - Amounts with currency: a maintained parser (candidate `price-parser`, BSD-3; UNVERIFIED pin, lane F reads its docs).
  - Identifiers with check digits (IBAN, card-like numbers, VIN): `python-stdnum` (LGPL-2.1+, AGPL-compatible;
    UNVERIFIED pin).
  - Labels decide the kind: "policy no.", "due date", "expires", "renewal", "premium", "amount due". Label lists live
    in versioned YAML, `backend/openpapers/facts/labels.yaml`, with generic words only.
  - Docling key-value items are used where present (UNVERIFIED that docling-core 2.110 emits them for forms; lane F
    checks).
  - With OD1 on, the local LLM proposes extra values; each must match words on the page to get a box.
  - A person can add a fact by drawing a box in the viewer; the words under it fill the value.
- **Data** (migration `00NN_facts`): `fact` (`public_id`, `blob_id`, `recipe`, `kind` CHECK frozen list below,
  `value_text`, `value_date`, `value_cents` bigint, `currency` char(3), `value_key` (normalised identifier, for
  grouping), `page_no`, `box real[4]` (0-1, top-left), `source` CHECK (`rule`, `layout_kv`, `local_llm`, `person`),
  `confidence` real, `state` CHECK (`suggested`, `confirmed`, `rejected`), `decided_by`, `decided_at`).
  - Indexes: (`blob_id`, `kind`) Q-facts-doc; partial (`value_date`) WHERE `value_date IS NOT NULL AND state <>
    'rejected'` Q-due; partial (`value_key`) WHERE `value_key IS NOT NULL` Q-key.
  - Kinds: `issue_date`, `due_date`, `expiry_date`, `renewal_date`, `warranty_end`, `period_start`, `period_end`,
    `amount_total`, `amount_due`, `premium`, `tax_amount`, `policy_number`, `account_number`, `customer_number`,
    `invoice_number`, `vin`, `plate`, `serial_number`, `provider`, `tax_year`.
  - Facts are per blob (content), like chunks. Every read joins document → `doc_reader`. Deciding needs edit rights on
    a document that holds the blob.
- **Routes:** `GET /v1/documents/{id}/facts`, `PATCH /v1/facts/{id}` (state, value), `POST /v1/documents/{id}/facts`
  (person-drawn), `GET /v1/facts?kind=&from=&to=&key=&cursor=` (keyset on (`value_date`, `id`)).
- **Privacy:** local only. Logs never carry values. Masked display is the default.
- **Tests:** `scripts/make_fact_fixtures.py` generates synthetic bills, policies, payslips and warranty cards with
  known values and boxes (no real data), plus scans of them. Unit: each recogniser, label → kind, masking. Contract:
  local LLM fake; a value not on the page is dropped. DB: plan tests for Q-facts-doc, Q-due, Q-key. Bench: precision
  and recall (§8 M6).

### B2 What's due: renewals, expiries, bills — value very high, cost M, 2b R — [D] OD2

- **Sees:** `/due` (overdue, this month, 90 days) and a bell. An opt-in per-person iCal feed and push through the
  self-hosted ntfy (a `run_ntfy` stack already exists on this server). Each item opens the fact's region. "Mark paid"
  or "renewed" closes an item; a newer version of the document closes the older one's renewal (B8).
- **Why others don't:** Docspell has due items over queries [s18]. Paperless-ngx composes it from scheduled workflows
  [s3]. paperless-ai and Suchi have calendars from LLM-extracted dates [s27] [s42]. None links the reminder to the
  rectangle that states the date; paperless-ai's sources carry no page or box [s26].
- **How:**
  - Migration `00NN_reminders`: `reminder_pref` (`person_id`, `kind`, `lead_days smallint[]`, `channel` CHECK (`app`,
    `ical`, `ntfy`)); `reminder_state` (`person_id`, `fact_id`, `status` CHECK (`open`, `done`, `snoozed`),
    `snooze_until`); `reminder_sent` (`person_id`, `fact_id`, `lead_days`, `sent_at`), unique for idempotency.
  - Beat task `due_scan` runs daily.
  - Routes: `GET /v1/due?cursor=`; `GET /v1/calendar/{token}.ics`, with a per-person token stored hashed, LAN only,
    and revocable; `PATCH /v1/due/{fact}`.
  - Client `clients/ntfy.py` with a timeout and the topic from a secret file.
- **Privacy:** push and calendar text say "Renewal due in 14 days" plus a link, with no title by default (titles opt
  in). Whether ntfy's iOS path relays through the public ntfy server, and with what content, is UNVERIFIED; lane R
  reads ntfy's docs. Calendar apps that sync through a cloud account would copy event text: the default text stays
  generic.
- **Tests:** frozen clock; a policy fixture with an expiry yields one push at each lead day (idempotent on rerun), the
  iCal VEVENT, and nothing for a person without `doc_reader`.

### B3 Verifiable answers — value high, cost S, 2b V

- **Sees:** each answer sentence is either cited (chip) or greyed "not backed by your documents". Any number or date in
  a cited sentence that does not appear in the cited passage is underlined "not found in the source". A "strict" switch
  (default on) drops unbacked sentences.
- **Why others don't:** Google warns Gemini may miss or invent a source [s50]. No product read checks numbers against
  the cited text (UNVERIFIED negative).
- **How:** Claude returns text blocks, each with its own citations [e11]. A block without citations that contains a
  digit, a date or more than 6 words is unbacked. Numbers and dates are normalised (dateparser; the amount parser of
  B1) and matched against the cited elements' text. Code: `services/ask_verify.py`, called from `services/ask.py`
  before `done`; SSE gains `verdict {block, backed, missing_values[]}`. System prompt: "every sentence cites".
- **Privacy:** no change. **Tests:** fakes with an uncited sentence, a wrong number, and a correct one (§8 M2-M3).

### B4 A receipt for every Ask, with masking — value high, cost S, 2b V — [D] OD3

- **Sees:** under each answer, "Sent to Anthropic: 6 passages, 4,210 characters, from 3 documents (titles), 2 numbers
  masked", with the exact text that was sent one tap away. `/settings/privacy` lists 90 days of receipts (counts,
  documents, pages, time, model; never the question).
- **Why others don't:** paperless-ai may send whole documents [s25]; OpenTranscribe masks PII but shows no per-request
  receipt (UNVERIFIED negative). Cloud apps process everything remotely [s54] [s65].
- **How:**
  - Masking before sending: identifier patterns (B1 recognisers) become `••••1234` in the passage text. The local
    answer view re-links the masked value to its region, so the person sees the full number on the page.
  - Migration `00NN_ask_receipts`: `ask_receipt` (`person_id`, `at`, `model`, `passages` smallint, `chars` int,
    `masked` smallint, `items` jsonb `[{document, page}]`), index (`person_id`, `at` DESC); a prune beat task at 90 days.
  - Code: `services/ledger.py`, `repos/ledger.py`.
- **Tests:** fake Anthropic records the request; the stored receipt matches it; the question appears in neither the
  receipt nor the logs; a masked number is absent from the request.

### B5 Packs: tax year, executor binder, insurance claim — value high, cost M, 2b K

- **Sees:** "New pack" from a template or a selection, which builds one PDF:
  - a cover and an index (document, date, pages);
  - a facts table with "p. N" references;
  - for templates, a checklist with gaps ("no home insurance policy found");
  - bookmarks per document, then each document's view PDF.
  The PDF downloads, or (phase 4) goes out through an expiring link.
- **Why others don't:** Paperless-ngx exports ZIP bundles [s3]; OpenTranscribe exports per file. No household app read
  builds an indexed binder with a gap checklist (UNVERIFIED negative).
- **How:**
  - Migration `00NN_packs`: `pack` (`public_id`, `owner_id`, `template`, `title`, `query` jsonb, `state`,
    `built_sha256`, `expires_at`); `pack_item` (`pack_id`, `document_id`, `ordinal`).
  - Templates in `config/pack_templates/*.yaml` (generic categories and fact kinds).
  - A Celery task renders the index HTML through Gotenberg's Chromium route, merges with Gotenberg's PDF-engine merge
    route (route name at 9.16.0 UNVERIFIED; lane K reads the Gotenberg docs) and adds outlines with pikepdf (MPL-2.0;
    pin UNVERIFIED).
  - Output in `store/packs/<uuid>.pdf`, purged at `expires_at` (7 days).
  - Access is checked again at build time. `sensitive` documents are included only with a confirm step: nothing leaves
    the house.
- **Tests:** a pack of three fixtures has the right page count, outline entries and index references; a document
  unshared between request and build is left out.

### B6 Document brief — value high, cost S-M, 2b V — [D] OD4

BLUF, key points, dates, amounts and actions, each bullet cited. Local LLM at upload (stage `brief`, queue `llm`) when
`LOCAL_LLM_URL` is set. Facts fill the dates and amounts, so the LLM only writes the prose. The prompt gets the
chunks with element ids and must answer with ids; a bullet that cites an id not offered, or that cites nothing, is
dropped. Without a local LLM: a "Make a brief" button. Whether that button may use Claude, sending at most 10
passages, is [D] OD4; Claude is never called automatically. Table `brief` (`blob_id`, `recipe`, `model`,
`items` jsonb). Tests: fake local LLM; a bullet with an unknown id is dropped.

### B7 Review queue and family inbox — value high, cost M, 2b Q

`/review` shows new documents (from upload, scanner, mail and libraries) with suggested tags, visibility, title, date
and facts, plus uncertain OCR lines (score under 0.6, from O2's sidecar). Keys: A accept, S skip, E edit. Suggestions
come from tag rules, date rules, facts and (OD1) the local LLM, and are never applied without a person, which is
stricter than OpenTranscribe's 0.75 auto-apply. Paperless-ngx's inbox tags are the nearest [s3]. Data: `review_item`
(`kind` CHECK (`new_document`, `fact`, `ocr_line`), `document_id`, `ref`, `state`), with a partial index on open
items. Tests: accepting a fact confirms it and bumps `revision`; a person sees only items of documents they may edit.

### B8 New version, not a duplicate — value medium-high, cost M, phase 2 T addition

"This looks like a newer version of *Car insurance 2025*: make it a version, or keep both." Signals: the same
`value_key` (policy or account number), text minhash similarity ≥ 0.6 (engine computes a 128-permutation minhash over
word 5-shingles during `analyze`), and a newer `doc_date`. Paperless-ngx detects exact duplicates by checksum and
offers "more like this" [s3]; none read proposes a version (UNVERIFIED negative). Table `similar_pair` (`a_blob`,
`b_blob`, `score`, `kind` CHECK (`duplicate`, `version`, `related`), `state`). Tests: fixture pairs (same policy, new
year) → `version`; unrelated pairs with phash collisions → nothing.

### B9 Compare over time — value medium-high, cost M, 2b V

The facts series for one key (for example `premium` by `value_date` for policy `••••1234`) as a table and a small
chart, each cell opening its region; no LLM needed. "Explain the change" runs Ask with retrieval spread over documents
(at most 2 chunks from each of 8 documents, ordered by `doc_date`), and the prompt asks for one cited claim per period.
OneDrive Copilot compares up to 5 files as a table [s62], with granularity not stated; nothing read builds a
multi-year series with region citations (UNVERIFIED negative).

### B10 Things (light entity pages) — value medium-high, cost S now, L later, 2b F + V; full pages in phase 4

A tap on any keyed fact (VIN, plate, policy, account) lists every document with that key (Q-key) and offers "name this
thing" (car, house, account). Search accepts `key:`. Full entity pages with people, addresses and curated links are
phase 4 (OD10). The `value_key` and `thing` shapes are what a later suite orchestrator joins (§7).

### B11 OCR line correction — value medium, cost M, 2b Q

Edit an uncertain line in place; the box stays; the corrected text replaces the line in an overlay layer
(`ocr_fix` table: `blob_id`, `page_no`, `line_box`, `text`, `by`, `at`). Chunk text and embedding are rebuilt for the
affected chunk only. The view PDF is never edited; the overlay feeds search and Ask. OpenTranscribe's segment edit is
the model. Tests: a corrected word becomes findable, and the old misspelling does not match.

### B12 Phone capture without an app store — value high, cost S, 2b W2 — [D] OD7

- A PWA: a web manifest, a service worker for the shell only (no document caching), and a share target so "Share →
  OpenPapers" from the phone's own scanner uploads the PDF. That scanner is Notes/Files [s57] or Drive scan [s52]:
  auto edge detection, multi-page, already on the phone.
- Plus an "Add from camera" button using `<input type=file accept=image/* capture>`.
- Web Share Target with files works in Chromium on Android; Safari on iOS support is UNVERIFIED (lane W2 checks MDN).
  If iOS lacks it, iOS users use the upload button or a Shortcut that posts to the upload API with a personal token
  (phase 3, service tokens).
- A native app (OpenProcessor has `op_phone_core`/`op_phone_ffi` for its own phone app) is phase 4.
- Privacy: the phone's own scanner runs on the device for Apple [s56]. Google's cloud scanner path is the person's
  choice, and the UI does not push it.

### B13 Fast first view, accessible everywhere — value medium, cost S, 2b W2 + M

The viewer opens from `analyze` (`00_plan.md` §10.1); this makes it a measured promise: time from upload end to page 1
visible, p95 ≤ 5 s born-digital and ≤ 8 s for a 2-page scan (§8 M4). Accessibility as a gate:

- axe-core in the browser tests, zero serious or critical findings on every route (package for Python Playwright
  UNVERIFIED, lane M picks a maintained one);
- citations as links with labels ("page 3, highlighted paragraph");
- a high-contrast token set; full keyboard paths;
- PDF.js's text layer readable by screen readers.

No competitor documents an accessibility level (UNVERIFIED negative).

### Not differentiators (keep honest)

Hybrid search, cited chat in general, custom fields, share links and e-mail intake are table stakes now ([s1] [s24]
[s13] [s19]). Cross-suite links are ours by construction (§1).

## 7. Ready for suite linking (later; seams only)

The owner wants a later orchestration that links photos, documents and transcripts across the suite. Nothing is built
for it now. These seams keep OpenPapers ready, and each is already in the plan or in this one:

| Seam | Shape | Where |
| --- | --- | --- |
| Stable public ids | `document.public_id`, `chunk.public_id`, `fact.public_id` (uuidv7), never reused; integer keys never leave | `00_plan.md` §9; B1 |
| Deep links | `/d/<id>?page=N&region=x0,y0,x1,y1` (0-1, top-left), stable across reprocessing | `00_plan.md` §13, §16 |
| Change feed | `/v1/suite/assets?updated_since=` + `/deleted`, `revision` as fingerprint, Family-visible only | `00_plan.md` §16 (phase 3) |
| Facts as typed, located values | `{kind, value_text, value_date, value_cents, currency, value_key, document, page, region}`; add `facts[]` to the suite asset answer (phase 3 SA addition) | B1; §10.3 |
| Keys for joining | `value_key` normalised (VIN upper-case without spaces, policy and account numbers digits-only), plus a SHA-256 of it with a suite-wide salt so an orchestrator can join without seeing the number [D OD11] | B1, B10 |
| Things | `thing {public_id, kind, name, keys[]}`, the counterpart of OpenTranscribe's speaker profiles and the photo app's people and places | B10 (phase 4 for full pages) |
| Times | `doc_date` and dated facts in ISO dates; transcripts and photos join on time windows | `00_plan.md` §9 |
| Service access | `service-access.md` tokens with on-behalf-of: an orchestrator is one more principal with read scopes | `00_plan.md` §15.3 |

## 8. Proof we are better: the scoreboard

A new tier `scoreboard` (server waves only; `scripts/bench/scoreboard.py` runs every metric and writes
`docs-site/docs/architecture/scoreboard.md` with the date, commit and corpus list). Targets are the bar for a v1
claim; a missed target blocks the claim, not the release.

| # | Metric | How measured | Target |
| --- | --- | --- | --- |
| M1 | **Citation precision@1** (page) and **region hit** (IoU ≥ 0.5 with the gold box) | Relevance set: the 40 fixture questions (`00_plan.md` §22.2) plus 60 GovDocs1 questions with gold (document, page, box) written by lane M (`tests/corpus/questions_govdocs1.tsv`). (a) hermetic: the fake Anthropic cites the top block, which measures retrieval and anchors; (b) live: real Haiku, 100 calls per run, owner's key (OD8) | page@1 ≥ 0.85; region hit ≥ 0.80 |
| M2 | **% answer sentences backed** by a valid region (B3) | Live run of M1, strict off, count backed blocks | ≥ 0.95 |
| M3 | **Number faithfulness**: numbers and dates in answers found in the cited text | Same run | 1.00 in strict mode (by construction), ≥ 0.97 with strict off |
| M4 | **Time to first view** | Playwright timestamps: upload done → page-1 image painted, 20 runs each: born-digital 20 pages, 2-page scan, DOCX | p95 ≤ 5 s / 8 s / 10 s |
| M5 | **Search recall@10 and MRR**, ours vs Paperless-ngx | 500 GovDocs1 files and the 60 GovDocs1 questions; document-level recall@10 and MRR for both; ours also page-level. Paperless-ngx 3.6.3 in a throwaway compose (`scripts/bench/paperless_compare.sh`, image by digest, no egress, under `.claude/tmp/`), queried through `/api/documents/?query=` (Tantivy) with default settings; its AI off (not comparable without the same LLM) | ours ≥ Paperless on recall@10 and MRR; report both, as measured |
| M6 | **Facts precision and recall**, box IoU | `tests/corpus/fact_labels.tsv` over the synthetic fact fixtures (born-digital and scanned) | precision ≥ 0.98 for auto-confirm kinds; recall ≥ 0.80; IoU ≥ 0.5 for ≥ 0.95 |
| M7 | **OCR character error rate** | `make_scan_fixtures.py` scans with the source text as truth: Tesseract vs OpenProcessor (tiled vs untiled) | report; OpenProcessor tiled ≤ Tesseract |
| M8 | **Zero egress during processing** | Corpus run with the worker on an internal network and the fake Anthropic counting requests | 0 requests, 0 failures caused by it |
| M9 | **Access leaks** | The db-tier leak test over search, Ask retrieval, facts, due, packs, feed | 0 |
| M10 | **Accessibility** | axe on every route at 1440 and 430 | 0 serious/critical |
| M11 | **Reminder correctness** | Frozen-clock test over the fact fixtures | every due fact once per lead day, none for non-readers |

## 9. Owner decisions (each with the recommendation)

**Decided by the owner, 2026-12-23:** every recommendation below is accepted, with these answers: **OD4** local brief at
upload plus a "Make a brief" button that may use Claude Haiku on press only (10-passage cap, never `sensitive`, with a
receipt); **OD5** English only (English OCR and search config, plus the `simple` fallback; no multilingual embedder);
**OD8** yes, both live comparisons (one throwaway Paperless-ngx run on GovDocs1 in a server wave, about 100 Haiku calls
per scoreboard run).

**Order of work (owner, 2026-12-23):** features first: the UI, the framework, the OpenSuite integration, the Hearth tool,
sign-in through the gate, and the engineering standards. Faster queueing and ingest, and a documents Rust engine in the
manner of OpenTranscribe's audio engine and OpenProcessor's engines (reusing what OpenProcessor's release branch already
has), come in a later **speed phase**, after the app, the suite layer and the integrations work. The phase-1 engine
stays as planned; it is not tuned beyond the §11.4 targets until then.

| # | Question | Recommendation |
| --- | --- | --- |
| OD1 | Facts extraction engine | **Rules on the page geometry by default; a local LLM (Hearth's llama-swap) as an optional second pass whose values must be found on the page; never Claude at processing** |
| OD2 | Reminder channels | **In-app plus a LAN iCal feed plus self-hosted ntfy**, generic text by default; e-mail later |
| OD3 | Mask identifiers in passages sent by Ask | **Yes**: account, card, policy and ID-like numbers become `••••1234`; the answer re-links to the full value locally |
| OD4 | Briefs without a local LLM | **Local only at upload. A "Make a brief" button may use Claude with the same 10-passage cap and a receipt, on press only.** Or keep briefs local-only |
| OD5 | Languages other than English | **Ask the family.** If yes: Tesseract language packs, per-chunk text-search config, a multilingual embedding model (re-embed); otherwise English plus the `simple` config fallback |
| OD6 | Handwriting | **Phase 4, local only** (OpenProcessor detection plus a local vision model per line); never a cloud OCR |
| OD7 | Phone capture | **PWA with a share target and the phone's own scanner in 2b**; native app in phase 4 |
| OD8 | Live benchmarks | **Yes**: one throwaway Paperless-ngx run on GovDocs1 (server wave) and 100 Haiku calls per scoreboard run |
| OD9 | Where phase 2b runs | **After wave 2, in the same lane wave as phase 3's OpenPapers lanes (SA, HT)**: no shared files, so phase 3's cross-repo waits do not idle the wave |
| OD10 | Entity pages | **Light "things" from keys in 2b; full pages in phase 4** |
| OD11 | Suite join keys | **Salted SHA-256 of `value_key` in the suite feed**, never the number |
| OD12 | Local LLM key | **Hearth issues per-app keys** for llama-swap (OpenPapers and OpenTranscribe each their own); else a shared key as a secret file |

## 10. Lane cards

Common rules: `.claude/work/phase1/00_common.md` (paths with the phase's `int/` branch). Model Sonnet, effort medium;
Opus for the phase-exit pipeline review. Plan sections for every card: `00_plan.md` §5, §7, §9, plus this file's
sections named on the card. Migrations: each lane writes its revision against the head it sees, and the coordinator
renumbers by merge order and checks one head.

### 10.1 Phase 2 additions (to the existing cards in `.claude/work/phase2/lanes.md`)

**O2 `ocr-op` (adds):** §4.2, §4.4.

- Files added: `clients/backends.py` (protocols and factories; the phase-1 embedder is wrapped, not moved), the OCR
  confidence sidecar `derived/<sha256>/r<recipe>/ocr_lines.json.zst` (line box, text, rec_score per page), and the
  settings `EMBED_BACKEND`, `RERANK_BACKEND`, `LOCAL_LLM_URL`, `LOCAL_LLM_MODEL`, `FACTS_LLM` in `settings.py`
  (small edit) and `.env.example`.
- Red first:
  - a dense page of 200 lines is OCRed in bands with no lost or duplicated line;
  - `min_rec_score` 0.3 is sent;
  - `/ocr/batch` is never called;
  - a 503 → `waiting_gpu`;
  - the first band's timeout is 60 s;
  - each backend factory returns the setting's choice.

**T `tags-dates-dupes` (adds):** B8.

- Files added: engine `analyze` emits `minhash` (128 u32) in its JSON (schema + Python models in one commit, with lane
  E's crate owners' review); migration piece `similar_pair`; `services/duplicates.py` gains `version` and `related`;
  the `/duplicates` page shows "newer version of".
- Red first: a same-policy new-year fixture pair → `version`; a phash-only collision → nothing.

**L `links-audit`:** no change. Pack links (phase 4) reuse its link rules.

**X `extras` (adds):** docs pages `using/{facts,due,review,packs,privacy}.md` are written by the 2b lanes, not X.

### 10.2 Phase 2b (new; base `int/2b` from `int/2`; seven lanes)

Merge order: F, Q, R, V, K, M, W2.

**F `facts`** — this file B1, B10 (keys), §4.3; `00_plan.md` §10.1

- Files: `backend/openpapers/facts/{__init__,recognizers,labels,normalize,mask,anchor}.py`, `facts/labels.yaml`,
  `pipeline/stages/facts.py` (+ one planner line), `clients/local_llm.py`, `services/facts.py`, `repos/facts.py`,
  `routes/facts.py`, `schemas/facts.py`, migration `00NN_facts`, `scripts/make_fact_fixtures.py`,
  `tests/fixtures/facts/**`, `tests/corpus/fact_labels.tsv`, `tests/unit/test_facts_*.py`,
  `tests/contract/test_local_llm.py`, `tests/fakes/local_llm.py`, `tests/db/test_query_plans_facts.py` (pending wave),
  contract export + types.
- Red first:
  - each recogniser on fixtures (date, amount, IBAN/VIN with check digits, label → kind);
  - every stored fact has a page and a box;
  - an LLM-proposed value not on the page is dropped;
  - masking keeps the last 4;
  - a reader without `doc_reader` gets 404 on facts.
- Checks: ruff, mypy, unit + contract, `export_openapi --check`.

**Q `review`** — B7, B11

- Files: `services/{review,ocr_fix}.py`, `repos/review.py`, `routes/review.py`, `schemas/review.py`,
  `pipeline/stages/review_seed.py`, migration `00NN_review` (`review_item`, `ocr_fix`), tests.
- Red first: accept, skip and edit on each kind; an `ocr_fix` re-chunks and re-embeds one chunk only; suggestions are
  never applied without a person.
- Checks: same.

**R `reminders`** — B2

- Files: `services/{reminders,notify}.py`, `repos/reminders.py`, `routes/{due,calendar}.py`, `schemas/due.py`,
  `clients/ntfy.py`, the `due_scan` beat entry, migration `00NN_reminders`, `tests/fakes/ntfy.py`, tests.
- Red first: frozen-clock lead days, idempotent sends, no item for a non-reader, the iCal token revoked → 404, push
  text without a title by default.
- Checks: same.

**V `assist`** — B3, B4, B6, B9, smart questions, saved views, operators, more-like-this, §5

- Files: `services/{ask_verify,ledger,brief,compare,saved_queries}.py`, edits to `services/ask.py` (verify, mask and
  receipt hooks) and `services/search.py` (operators, `key:`, more-like-this, rerank seam), `repos/{ledger,briefs,
  saved_queries}.py`, `routes/{brief,saved_queries}.py` and the additions to `routes/ask.py`,
  `pipeline/stages/brief.py`, migration `00NN_assist` (`ask_receipt`, `brief`, `saved_query`), tests.
- Red first:
  - an uncited block is flagged;
  - a wrong number is flagged;
  - a masked number is absent from the request the fake Anthropic recorded;
  - the receipt matches the request, and no question is stored;
  - a brief bullet with an unknown element id is dropped;
  - the compare spread holds at most 2 chunks per document.
- Checks: same.

**K `packs-bulk`** — B5, G6, G13

- Files: `services/{packs,bulk}.py`, `repos/packs.py`, `routes/{packs,bulk}.py`, `pipeline/stages/pack_build.py`, a
  merge method in `clients/gotenberg.py`, `config/pack_templates/*.yaml`, migration `00NN_packs`, tests. Bulk edit:
  `POST /v1/documents/bulk {ids[], set_tags, remove_tags, visibility, doc_date}` with at most 500 ids, each checked
  against edit rights, in one set statement per change, `revision` bumped, and links revoked on narrowing (reusing L's
  service).
- Red first: the pack page count and outline; a document unshared before the build is excluded; a bulk change without
  edit rights on one id refuses the whole request.
- Checks: same.

**M `measure`** — §8

- Files: `scripts/bench/{scoreboard,citation_eval,facts_eval,ttfv,ocr_cer}.py`, `scripts/bench/paperless_compare.sh`,
  `tests/corpus/questions_govdocs1.tsv`, `scripts/guards/tiers.toml` (tier `scoreboard`, small edit),
  `scripts/wave.sh` (step `scoreboard`, small edit), `docs-site/docs/architecture/scoreboard.md` (template).
- Red first: each metric's maths on a hand-made table (IoU, recall@10, MRR, CER).
- Checks: ruff, mypy, unit, shellcheck.

**W2 `web-assistant`** — §5, B1-B7, B9-B13 UI

- Files: `frontend/src/routes/{facts,due,review,packs,settings/privacy}/**`; the viewer's Facts tab and region-draw
  tool; the brief block; verify styling and the receipt panel in `lib/ask`; the compare table; the bulk-select bar;
  `frontend/static/manifest.webmanifest`, `src/service-worker.ts` (shell only), the share target route; high-contrast
  tokens in `app.css`; `tests/e2e/test_{facts,due,review,packs,a11y}.py` (pending wave).
- Red first: the region-draw maths at rotation 0/90; the masked value toggle; verify verdict rendering.
- Checks: `npm run check`, lint, format, `types:check`, knip, build, vitest; a look in the browser on `DISPLAY=:11`.

**Wave 2b:**

- as wave 2;
- plus `scripts/wave.sh scoreboard` (M1 hermetic, M3-M11), with M1 live and M5 only with OD8 = yes;
- plus the e2e flows: a policy fixture → facts → confirm → due item → push to the fake ntfy → pack → Ask in verify
  mode with a receipt.

Exit: Opus pipeline review; cleanup line.

### 10.3 Phase 3 additions

- **SA:** the suite asset answer gains `facts[]` (kind, value_date, value_cents, currency, salted key hash, page,
  region), from Family-visible documents only. `contracts/suite-feed.schema.json` and the fixtures change in the same
  commit. Red first: no fact of a `private` document is in the feed.
- **HT:** the Hearth tool gains `list_due(days=30)` and `get_facts(query)`, each returning deep links with page and
  region. Red first: an unmapped user is refused; values are masked unless the fact kind is a date or an amount.

### 10.4 Phase 4 list (no cards yet)

Handwriting (OD6), native phone app, full entity pages, page edit as new versions (G7), barcode splitting (G8),
comments and annotations (G14), a workflow engine (G4) only if the household asks, pack links, did-you-mean, photo
visual search through `/embed/image`, encryption at rest (G15).

## 11. Corrections for `00_plan.md` (coordinator applies; this pass changes nothing else)

- §4 Paperless-ngx row: "LLM tagging that sends whole documents out" → Paperless-ngx 3.x has built-in, opt-in LLM
  suggestions and RAG chat (Ollama or OpenAI-compatible) since 3.0.0, and its chat cites documents, not pages [s1] [s2].
- §4 Nextcloud row and §12.3: Context Chat keeps per-user access lists but **ignores File Access Control rules**
  [s34] [s36]. Keep "filter inside the query" as our rule, without implying others filter after.
- §4 paperless-ai row: 4.x is a standalone archive with roles, links, workflows, an iCal deadline calendar and cited
  chat without pages [s24] [s27] [s29].
- §10.3: `inference` scope confirmed for `/ocr/predict`; tiling, `min_rec_score`, no `/ocr/batch` and cold-start
  timeouts (§4.2) join lane O2's red-first list.
- §24 relay mail to OpenProcessor: question 4 is answered (lines only); add "is accented Latin text in the PP-OCRv6
  dictionary?" and "will `ppocr_rs` keep the `/ocr/predict` contract?"
- New relay mail to Hearth: a per-app llama-swap key for OpenPapers (OD12) and the batch rate it accepts on GPU 0.
- New relay mail to OpenTranscribe: which local LLM endpoint and model it uses, and whether `ot-engine` embeddings or
  rerank will be offered as a service.

## 12. Sources (all read 2026-12-23)

Self-hosted document apps:

- [s1] <https://github.com/paperless-ngx/paperless-ngx/releases/tag/v3.0.0>
- [s2] <https://raw.githubusercontent.com/paperless-ngx/paperless-ngx/main/src/paperless_ai/chat.py>
- [s3] <https://raw.githubusercontent.com/paperless-ngx/paperless-ngx/main/docs/usage.md>
- [s4] <https://raw.githubusercontent.com/paperless-ngx/paperless-ngx/main/docs/advanced_usage.md>
- [s5] <https://raw.githubusercontent.com/paperless-ngx/paperless-ngx/main/src/paperless_ai/ai_classifier.py>
- [s6] <https://github.com/paperless-ngx/paperless-ngx/pull/14507>
- [s7] <https://raw.githubusercontent.com/paperless-ngx/paperless-ngx/main/src/documents/models.py>
- [s8] <https://github.com/paperless-ngx/paperless-ngx/wiki/Related-Projects>
- [s9] <https://raw.githubusercontent.com/paperless-ngx/paperless-ngx/main/docs/configuration.md>
- [s10] <https://github.com/paperless-ngx/paperless-ngx/blob/dev/src/documents/views.py>
- [s11] <https://api.github.com/repos/paperless-ngx/paperless-ngx/releases/latest> (3.6.3, 2026-12-21)
- [s12] <https://github.com/papra-hq/papra/releases> (26.8.0, 2026-12-18; mobile 1.1.1)
- [s13] <https://docs.papra.app/changelog/>
- [s14] <https://docs.papra.app/self-hosting/configuration/>
- [s15] <https://raw.githubusercontent.com/papra-hq/papra/main/apps/mobile/package.json>
- [s16] <https://docs.papra.app/guides/document-encryption/>
- [s17] <https://docspell.org/docs/features/> (0.44.0, 2026-12-12)
- [s18] <https://docspell.org/docs/webapp/notification/>
- [s19] <https://docspell.org/docs/webapp/share/>
- [s20] <https://docspell.org/docs/joex/file-processing/>
- [s21] <https://github.com/docspell/android-client>
- [s22] <https://docs.mayan-edms.com/chapters/features.html> (seen through search excerpts: the site refused the fetch)
- [s23] <https://pypi.org/pypi/mayan-edms/4.12.2/json>

AI add-ons and newer apps:

- [s24] <https://github.com/clusterzx/paperless-ai/releases> (4.12.0, 2026-12-20; 4.10.0 access fixes)
- [s25] <https://github.com/clusterzx/paperless-ai/blob/main/docs/guide/ask-your-archive.md>
- [s26] <https://github.com/clusterzx/paperless-ai/blob/main/src/shared/api.ts>
- [s27] <https://github.com/clusterzx/paperless-ai/blob/main/docs/guide/calendar.md>
- [s28] <https://github.com/clusterzx/paperless-ai/blob/main/src/shared/workflows.ts>
- [s29] <https://github.com/clusterzx/paperless-ai/blob/main/docs/guide/built-in-archive.md>
- [s30] <https://github.com/clusterzx/paperless-ai/blob/main/docs/guide/ocr.md>
- [s31] <https://github.com/clusterzx/paperless-ai/blob/main/README.md>
- [s32] <https://github.com/icereed/paperless-gpt> (0.31.0, 2026-10-14)
- [s33] <https://github.com/icereed/paperless-gpt/blob/main/docs/workflows.md>
- [s42] <https://github.com/johnnybravo-xyz/suchi> (0.8.0, 2026-12-22)
- [s43] <https://lemmary.app/>
- [s44] <https://github.com/Cinnamon/kotaemon> (0.12.0)
- [s45] <https://github.com/infiniflow/ragflow/blob/main/web/src/components/document-preview/pdf-preview.tsx> (1.1.0)
- [s46] <https://github.com/Mintplex-Labs/anything-llm>
- [s47] <https://github.com/admonstrator/paperless-ai-next>

Nextcloud:

- [s34] <https://docs.nextcloud.com/server/latest/admin_manual/ai/app_context_chat.html>
- [s35] <https://github.com/nextcloud/context_chat_backend/blob/master/context_chat_backend/chain/one_shot.py>
- [s36] <https://github.com/nextcloud/context_chat_backend/blob/master/context_chat_backend/vectordb/pgvector.py>
- [s37] <https://github.com/nextcloud/context_chat_backend/blob/master/context_chat_backend/chain/ingest/doc_loader.py>
- [s38] <https://nextcloud.com/blog/nextcloud-hub26-summer/>
- [s39] <https://github.com/nextcloud/server/tree/master/apps/files_reminders>
- [s40] <https://github.com/nextcloud/ios/blob/master/iOSClient/Scan%20document/NCUploadScanDocument.swift>
- [s41] <https://docs.nextcloud.com/server/latest/admin_manual/ai/overview.html>

Cloud references:

Google:

- [s48] <https://support.google.com/drive/answer/16686465>
- [s49] <https://support.google.com/drive/answer/16963068>
- [s50] <https://support.google.com/drive/answer/16813283>
- [s51] <https://support.google.com/drive/answer/2494893>
- [s52] <https://support.google.com/drive/answer/3145835>
- [s53] <https://support.google.com/drive/answer/176692>
- [s54] <https://support.google.com/gemini/answer/16836988>
- [s55] <https://workspaceupdates.googleblog.com/2026/04/ask-gemini-in-drive-now-generally-available.html>

Apple:

- [s56] <https://support.apple.com/guide/iphone/siri-ai-ask-siri-about-whats-on-your-screen-iphmk4p88mkuky/ios>
- [s57] <https://support.apple.com/guide/iphone/scan-text-and-documents-iph653f28965/ios>
- [s58] <https://support.apple.com/guide/iphone/search-notes-iphb8628c6b8/ios>
- [s59] <https://www.apple.com/ios/feature-availability/>
- [s60] <https://support.apple.com/guide/iphone/share-files-and-folders-in-icloud-drive-iph17f9f92a6/ios>

Microsoft:

- [s61] <https://support.microsoft.com/en-us/office/frequently-asked-questions-about-copilot-in-onedrive-1bd55d10-7c46-417c-ab3d-e9c7be346947>
- [s62] <https://support.microsoft.com/en-us/onedrive/compare-your-files-with-copilot-in-onedrive>
- [s63] <https://support.microsoft.com/en-us/office/share-onedrive-files-and-folders-9fcc2f7d-de0c-4cec-93b0-a82024800c07>
- [s64] <https://support.microsoft.com/en-us/office/scan-a-whiteboard-document-business-card-or-photo-in-onedrive-for-ios-7b5425d5-754f-4201-b88f-13fc765d7d3a>
- [s65] <https://support.microsoft.com/en-us/privacy/copilot-in-microsoft-365-apps-for-home-your-data-and-privacy>

Adobe (helpx pages through search excerpts: the site refused the fetch):

- [s66] <https://helpx.adobe.com/acrobat/desktop/use-acrobat-ai/generative-ai-features/ai-get-answers.html>
- [s67] <https://helpx.adobe.com/acrobat/desktop/explore-pdf-spaces/view-citations.html>
- [s68] <https://helpx.adobe.com/acrobat/desktop/explore-pdf-spaces/supported-formats-limitations.html>
- [s69] <https://news.adobe.com/news/2025/02/acrobat-ai-assistant-contracts>
- [s70] <https://www.adobe.com/devnet-docs/adobescan/ios/en/scan.html>

Dropbox:

- [s71] <https://help.dropbox.com/installs/dash-deprecation>
- [s72] <https://help.dropbox.com/view-edit/summarize-and-ask-questions-in-dash>
- [s73] <https://help.dropbox.com/share/set-link-permissions>
- [s74] <https://help.dropbox.com/create-upload/document-scanning>

Models:

- [s75] <https://paddlepaddle.github.io/PaddleOCR/main/en/version3.x/algorithm/PP-OCRv5/PP-OCRv5.html>
- [s76] <https://huggingface.co/blog/ocr-open-models>
- [s77] <https://ibm.com/new/announcements/granite-docling-end-to-end-document-conversion>

From `00_plan.md` §25:

- [e11] Claude search results and citations
  - <https://platform.claude.com/docs/en/build-with-claude/search-results>
  - <https://platform.claude.com/docs/en/build-with-claude/citations>

Local reads (read only, 2026-12-23):

- OpenTranscribe (`/mnt/nvm/repos/transcribe-app`): the files listed in §3.
- OpenProcessor and Hearth: the files listed in §4.1.
- This repo: `docs/design/{00_plan,spike_results}.md`, `.claude/work/phase{1,2,3}/*.md`.
