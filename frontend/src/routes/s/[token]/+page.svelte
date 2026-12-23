<script lang="ts">
  import { resolve } from '$app/paths';
  import type { GuestDocument } from '#lib/api/types.ts';
  import Page from '#lib/components/Page.svelte';
  import LoadMore from '#lib/library/LoadMore.svelte';
  import PageImages from '#lib/viewer/PageImages.svelte';

  let { data, form } = $props();
</script>

<svelte:head><meta name="referrer" content="strict-origin" /></svelte:head>

<Page title={data.document?.title ?? 'A shared document'} problem={form?.problem}>
  {#if data.document}
    {#if data.document.allow_download}
      <div class="row">
        <a
          class="chip"
          href={resolve('/s/[token]/file', { token: data.token })}
          data-sveltekit-reload
          download
        >
          Download
        </a>
      </div>
    {/if}
    {#if !data.document.pages.items.length}
      <p class="notice panel">There is nothing to show yet.</p>
    {/if}
    <LoadMore
      first={data.document.pages.items}
      cursor={data.document.pages.next_cursor}
      url="/s/{data.token}/pages"
      items={(answer: GuestDocument['pages']) => answer.items}
    >
      {#snippet list(shown: GuestDocument['pages']['items'])}
        <PageImages pages={shown} imageUrl={(n) => `/s/${data.token}/pages/${n}/image?size=page`} />
      {/snippet}
    </LoadMore>
  {:else}
    <form method="POST" action="?/open" class="panel stack narrow">
      <label for="passphrase">Passphrase, if you were given one</label>
      <input id="passphrase" name="passphrase" type="password" autocomplete="off" />
      <button class="chip primary">Open document</button>
    </form>
  {/if}
</Page>
