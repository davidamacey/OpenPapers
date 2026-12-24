<script lang="ts">
  import { resolve } from '$app/paths';
  import type { GuestDocument } from '#lib/api/types.ts';
  import Page from '#lib/components/Page.svelte';
  import EmptyState from '#lib/components/ui/EmptyState.svelte';
  import ErrorState from '#lib/components/ui/ErrorState.svelte';
  import Icon from '#lib/components/ui/Icon.svelte';
  import PageShell from '#lib/components/ui/PageShell.svelte';
  import LoadMore from '#lib/library/LoadMore.svelte';
  import PageImages from '#lib/viewer/PageImages.svelte';

  let { data, form } = $props();
</script>

<svelte:head><meta name="referrer" content="strict-origin" /></svelte:head>

{#if data.document}
  <Page title={data.document.title} problem={form?.problem}>
    {#snippet actions()}
      {#if data.document?.allow_download}
        <a
          class="btn"
          href={resolve('/s/[token]/file', { token: data.token })}
          data-sveltekit-reload
          download
        >
          <Icon name="download" /> Download
        </a>
      {/if}
    {/snippet}
    {#if !data.document.pages.items.length}
      <EmptyState icon="file-text" title="There is nothing to show yet" />
    {/if}
    <div class="mx-auto max-w-4xl">
      <LoadMore
        first={data.document.pages.items}
        cursor={data.document.pages.next_cursor}
        url="/s/{data.token}/pages"
        items={(answer: GuestDocument['pages']) => answer.items}
      >
        {#snippet list(shown: GuestDocument['pages']['items'])}
          <PageImages
            pages={shown}
            imageUrl={(n) => `/s/${data.token}/pages/${n}/image?size=page`}
          />
        {/snippet}
      </LoadMore>
    </div>
  </Page>
{:else}
  <!-- Provenance: the centred card is OpenCutRoom's frontend/src/routes/login/+page.svelte. -->
  <PageShell title="A shared document">
    <form
      method="POST"
      action="?/open"
      class="surface mx-auto mt-12 flex max-w-sm flex-col gap-3 p-4"
    >
      <div class="flex items-center gap-2">
        <img src="/favicon.svg" alt="" class="size-6" />
        <h1 class="text-h1 font-semibold">A shared document</h1>
      </div>
      {#if form?.problem}<ErrorState message={form.problem} />{/if}
      <div>
        <label class="label" for="passphrase">Passphrase, if you were given one</label>
        <input class="input" id="passphrase" name="passphrase" type="password" autocomplete="off" />
      </div>
      <button class="btn btn-primary">Open document</button>
    </form>
  </PageShell>
{/if}
