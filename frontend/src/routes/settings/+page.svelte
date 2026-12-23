<script lang="ts">
  import { resolve } from '$app/paths';
  import Page from '#lib/components/Page.svelte';
  import Icon from '#lib/components/ui/Icon.svelte';
  import OriginalsSetting from '#lib/settings/OriginalsSetting.svelte';

  let { data, form } = $props();
</script>

<Page title="Settings" problem={form?.problem ?? data.problem}>
  <div class="max-w-2xl space-y-4">
    <form method="POST" action="?/ask" class="surface space-y-3 p-4">
      <h2 class="text-title font-semibold">Ask</h2>
      <label class="flex min-h-8 items-center gap-2 text-body">
        <input type="checkbox" name="ask_enabled" checked={data.me?.ask_enabled} />
        Let Ask read passages of my documents
      </label>
      <button class="btn btn-primary">Save</button>
    </form>

    {#if data.originals !== null}
      <OriginalsSetting purge={data.originals} />
    {/if}

    {#if data.admin}
      <section class="surface flex flex-wrap items-center justify-between gap-3 p-4">
        <div>
          <h2 class="text-title font-semibold">Folders and mail</h2>
          <p class="text-body text-fg-2">Folders and mailboxes the server reads documents from.</p>
        </div>
        <a class="btn" href={resolve('/settings/sources')}>
          <Icon name="folder-open" /> Folders and mail
        </a>
      </section>
    {/if}
  </div>
</Page>
