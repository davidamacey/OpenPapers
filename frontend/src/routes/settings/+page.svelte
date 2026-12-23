<script lang="ts">
  import { resolve } from '$app/paths';
  import Page from '#lib/components/Page.svelte';
  import OriginalsSetting from '#lib/settings/OriginalsSetting.svelte';

  let { data, form } = $props();
</script>

<Page title="Settings" problem={form?.problem ?? data.problem}>
  <form method="POST" action="?/ask" class="panel stack narrow">
    <label>
      <input type="checkbox" name="ask_enabled" checked={data.me?.ask_enabled} />
      Let Ask read passages of my documents
    </label>
    <button class="chip primary">Save</button>
  </form>

  {#if data.originals !== null}
    <OriginalsSetting purge={data.originals} />
  {/if}

  {#if data.admin}
    <p class="row"><a class="chip" href={resolve('/settings/sources')}>Folders and mail</a></p>
  {/if}
</Page>
