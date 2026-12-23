<script lang="ts">
  import { resolve } from '$app/paths';
  import Page from '#lib/components/Page.svelte';
  import PageImages from '#lib/viewer/PageImages.svelte';

  let { data, form } = $props();
</script>

<svelte:head><meta name="referrer" content="no-referrer" /></svelte:head>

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
    <PageImages
      pages={data.document.pages}
      imageUrl={(n) => `/s/${data.token}/pages/${n}/image?size=page`}
    />
  {:else}
    <form method="POST" action="?/open" class="panel stack narrow">
      <label for="passphrase">Passphrase, if you were given one</label>
      <input id="passphrase" name="passphrase" type="password" autocomplete="off" />
      <button class="chip primary">Open document</button>
    </form>
  {/if}
</Page>
