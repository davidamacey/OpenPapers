<!-- Provenance: the asking is adapted from OpenSuite's routes/ask/+page.svelte (commit 4752f1a). -->
<script lang="ts">
  import { onDestroy } from 'svelte';
  import { afterNavigate, goto } from '$app/navigation';
  import { resolve } from '$app/paths';
  import { page } from '$app/state';
  import type { Refusal } from '#lib/api/types.ts';
  import Answer from '#lib/ask/Answer.svelte';
  import SourceCard from '#lib/ask/SourceCard.svelte';
  import { readAskEvents } from '#lib/ask/sse.ts';
  import { applyAskEvent, endAsk, failAsk, newAsk, type AskState } from '#lib/ask/state.ts';
  import Page from '#lib/components/Page.svelte';
  import { apiParams, readFilters, type Filters } from '#lib/library/query.ts';
  import QueryBar from '#lib/search/QueryBar.svelte';

  const filters = $derived(readFilters(page.url.searchParams));
  let answer = $state<AskState | null>(null);
  let running: AbortController | undefined;

  function body({ q, ...rest }: Filters, document: string | null) {
    const chosen = Object.fromEntries(apiParams(rest));
    if (document) chosen.document = document;
    return JSON.stringify({ q, filters: chosen });
  }

  async function ask(question: string, signal: AbortSignal): Promise<void> {
    let current = newAsk();
    const show = (next: AskState) => {
      // A newer question owns the page.
      if (!signal.aborted) answer = current = next;
    };
    show(current);
    try {
      const response = await fetch('/v1/ask', {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body: question,
        signal
      });
      if (response.status === 401) {
        const here = encodeURIComponent(page.url.pathname + page.url.search);
        await goto(resolve(`/signin?next=${here}`));
        return;
      }
      if (!response.ok || !response.body) {
        const refusal = (await response.json().catch(() => null)) as Refusal | null;
        show(failAsk(current, refusal?.message));
        return;
      }
      for await (const event of readAskEvents(response.body)) show(applyAskEvent(current, event));
      show(endAsk(current));
    } catch {
      show(endAsk(current));
    }
  }

  // Runs on arrival and on every new question.
  afterNavigate(() => {
    running?.abort();
    answer = null;
    if (!filters.q) return;
    running = new AbortController();
    void ask(body(filters, page.url.searchParams.get('document')), running.signal);
  });

  onDestroy(() => running?.abort());
</script>

<Page
  title="Ask"
  description="Asking sends your question and up to 10 passages you may read to Anthropic. Never whole documents, files or anything tagged sensitive."
>
  <QueryBar mode="ask" {filters} />
  <noscript>
    <p class="surface mb-4 p-3 text-body">Asking needs JavaScript. Search works without it.</p>
  </noscript>

  {#if answer}
    <Answer {answer} />
    {#if answer.sources.length}
      <h2 class="mt-6 mb-2 text-title font-semibold">Sources</h2>
      <ul class="card-grid">
        {#each answer.sources as source (source.n)}
          <li><SourceCard {source} /></li>
        {/each}
      </ul>
    {/if}
  {/if}
</Page>
