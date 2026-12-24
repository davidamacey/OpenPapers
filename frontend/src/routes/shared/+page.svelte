<script lang="ts">
  import { resolve } from '$app/paths';
  import type { DocumentCard as Card, DocumentList, LinkList } from '#lib/api/types.ts';
  import Page from '#lib/components/Page.svelte';
  import EmptyState from '#lib/components/ui/EmptyState.svelte';
  import DocumentCard from '#lib/library/DocumentCard.svelte';
  import LoadMore from '#lib/library/LoadMore.svelte';
  import { dayOf } from '#lib/words.ts';

  let { data, form } = $props();
</script>

<Page
  title="Shared"
  description="The links you made, and what others share with you."
  problem={data.links.problem ?? data.shared.problem ?? form?.problem}
>
  <h2 class="mb-2 text-title font-semibold">Links I made</h2>
  <LoadMore
    first={data.links.data?.items ?? []}
    cursor={data.links.data?.next_cursor ?? null}
    url="/v1/links"
    items={(answer: LinkList) => answer.items}
  >
    {#snippet list(shown: LinkList['items'])}
      {#if shown.length}
        <ul class="surface divide-y divide-line">
          {#each shown as link (link.id)}
            <li class="flex flex-wrap items-center gap-x-3 gap-y-1 p-3">
              <div class="min-w-0 flex-1">
                <a
                  class="font-medium break-words hover:text-accent"
                  href={resolve('/d/[id]', { id: link.document_id })}
                >
                  {link.title}
                </a>
                <p class="text-meta text-fg-3">
                  {link.ended ? 'Made' : 'Ends'}
                  {dayOf(link.ended ? link.created_at : link.expires_at)} · opened {link.uses}{link.max_uses
                    ? ` of ${link.max_uses}`
                    : ''}
                  {link.passphrase ? '· passphrase' : ''}
                  {link.allow_download ? '· download allowed' : ''}
                </p>
              </div>
              {#if link.ended}
                <span class="chip chip-danger">No longer works</span>
              {:else}
                <form method="POST" action="?/revoke">
                  <input type="hidden" name="id" value={link.id} />
                  <button class="btn-sm">Revoke</button>
                </form>
              {/if}
            </li>
          {/each}
        </ul>
      {:else}
        <EmptyState icon="link-2" title="You have made no links" />
      {/if}
    {/snippet}
  </LoadMore>

  <h2 class="mt-8 mb-2 text-title font-semibold">Shared with me</h2>
  <LoadMore
    first={data.shared.data?.items ?? []}
    cursor={data.shared.data?.next_cursor ?? null}
    url="/v1/documents?scope=shared"
    items={(answer: DocumentList) => answer.items}
  >
    {#snippet list(shown: Card[])}
      {#if shown.length}
        <ul class="card-grid">
          {#each shown as document (document.id)}
            <li><DocumentCard {document} /></li>
          {/each}
        </ul>
      {:else}
        <EmptyState icon="share-2" title="Nothing has been shared with you" />
      {/if}
    {/snippet}
  </LoadMore>
</Page>
