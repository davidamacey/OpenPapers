<script lang="ts">
  import { resolve } from '$app/paths';
  import Page from '#lib/components/Page.svelte';
  import DocumentCard from '#lib/library/DocumentCard.svelte';
  import { dayOf } from '#lib/words.ts';

  let { data, form } = $props();
</script>

<Page title="Shared" problem={data.links.problem ?? data.shared.problem ?? form?.problem}>
  <h2>Links I made</h2>
  <ul class="grid">
    {#each data.links.data?.items ?? [] as link (link.id)}
      <li class="panel stack">
        <a href={resolve('/d/[id]', { id: link.document_id })}>{link.title}</a>
        <span class="soft">
          Ends {dayOf(link.expires_at)} · opened {link.uses}{link.max_uses
            ? ` of ${link.max_uses}`
            : ''}
          {link.allow_download ? '· download allowed' : ''}
        </span>
        {#if link.revoked}
          <span class="problem">Revoked</span>
        {:else}
          <form method="POST" action="?/revoke">
            <input type="hidden" name="id" value={link.id} />
            <button class="chip">Revoke</button>
          </form>
        {/if}
      </li>
    {/each}
  </ul>

  <h2>Shared with me</h2>
  <ul class="grid">
    {#each data.shared.data?.items ?? [] as document (document.id)}
      <li><DocumentCard {document} /></li>
    {/each}
  </ul>
</Page>

<style>
  a {
    color: var(--accent);
  }
</style>
