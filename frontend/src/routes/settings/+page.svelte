<script lang="ts">
  import Page from '#lib/components/Page.svelte';
  import { dayOf } from '#lib/words.ts';

  let { data, form } = $props();
</script>

<Page title="Settings" problem={form?.problem}>
  <form method="POST" action="?/ask" class="panel stack narrow">
    <label>
      <input type="checkbox" name="ask_enabled" checked={data.me?.ask_enabled} />
      Let Ask read passages of my documents
    </label>
    <button class="chip primary">Save</button>
  </form>

  {#if data.sources}
    <ul class="grid">
      {#each data.sources.items as source (source.id)}
        <li class="panel stack">
          <strong>{source.name}</strong>
          <span class="soft">{source.kind} {dayOf(source.last_scan_at)}</span>
          <form method="POST" action="?/scan">
            <input type="hidden" name="id" value={source.id} />
            <button class="chip">Scan now</button>
          </form>
        </li>
      {/each}
    </ul>
  {/if}
</Page>
