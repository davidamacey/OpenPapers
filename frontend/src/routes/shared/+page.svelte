<script lang="ts">
  import { resolve } from '$app/paths';
  import type { DocumentCard as Card, DocumentList, LinkList } from '#lib/api/types.ts';
  import Page from '#lib/components/Page.svelte';
  import DocumentCard from '#lib/library/DocumentCard.svelte';
  import LoadMore from '#lib/library/LoadMore.svelte';
  import { dayOf } from '#lib/words.ts';

  let { data, form } = $props();
</script>

<Page title="Shared" problem={data.links.problem ?? data.shared.problem ?? form?.problem}>
  <h2>Links I made</h2>
  <LoadMore
    first={data.links.data?.items ?? []}
    cursor={data.links.data?.next_cursor ?? null}
    url="/v1/links"
    items={(answer: LinkList) => answer.items}
  >
    {#snippet list(shown: LinkList['items'])}
      <ul class="grid">
        {#each shown as link (link.id)}
          <li class="panel stack">
            <a href={resolve('/d/[id]', { id: link.document_id })}>{link.title}</a>
            <span class="soft">
              {link.ended ? 'Made' : 'Ends'}
              {dayOf(link.ended ? link.created_at : link.expires_at)} · opened {link.uses}{link.max_uses
                ? ` of ${link.max_uses}`
                : ''}
              {link.passphrase ? '· passphrase' : ''}
              {link.allow_download ? '· download allowed' : ''}
            </span>
            {#if link.ended}
              <span class="problem">No longer works</span>
            {:else}
              <form method="POST" action="?/revoke">
                <input type="hidden" name="id" value={link.id} />
                <button class="chip">Revoke</button>
              </form>
            {/if}
          </li>
        {:else}
          <li class="panel stack">You have made no links.</li>
        {/each}
      </ul>
    {/snippet}
  </LoadMore>

  <h2>Shared with me</h2>
  <LoadMore
    first={data.shared.data?.items ?? []}
    cursor={data.shared.data?.next_cursor ?? null}
    url="/v1/documents?scope=shared"
    items={(answer: DocumentList) => answer.items}
  >
    {#snippet list(shown: Card[])}
      <ul class="grid">
        {#each shown as document (document.id)}
          <li><DocumentCard {document} /></li>
        {:else}
          <li class="panel stack">Nothing has been shared with you.</li>
        {/each}
      </ul>
    {/snippet}
  </LoadMore>
</Page>

<style>
  a {
    color: var(--accent);
  }
</style>
