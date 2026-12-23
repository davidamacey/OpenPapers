<script lang="ts">
  import Page from '#lib/components/Page.svelte';
  import { pending } from '#lib/library/pending.svelte.ts';
  import type { UploadFields } from '#lib/library/upload.ts';
  import UploadItem from '#lib/library/UploadItem.svelte';

  let { data } = $props();

  let chosen = $derived(data.me?.default_visibility ?? '');
  let tags = $state('');
  let queue = $state<{ key: number; file: File; fields: UploadFields }[]>([]);
  let count = 0;

  // Each file keeps the choices that stood when it was added.
  function add(files: Iterable<File>): void {
    const fields = {
      visibility: chosen,
      tags: tags
        .split(',')
        .map((tag) => tag.trim())
        .filter(Boolean),
      keepBoth: false
    };
    for (const file of files) queue.push({ key: (count += 1), file, fields });
  }

  function picked(event: Event): void {
    const input = event.currentTarget as HTMLInputElement;
    add(input.files ?? []);
    input.value = '';
  }

  $effect(() => {
    if (pending.length) add(pending.splice(0));
  });
</script>

<Page title="Upload">
  {#if data.me?.can_upload}
    <div class="panel stack narrow">
      <label for="visibility">Who can see them</label>
      <select id="visibility" bind:value={chosen}>
        {#each data.me.visibility_options as option (option.value)}
          <option value={option.value}>{option.label}</option>
        {/each}
      </select>
      <label for="tags">Tags, separated by commas</label>
      <input id="tags" bind:value={tags} autocomplete="off" />
      <label for="files">Files (or drop them anywhere on the page)</label>
      <input id="files" type="file" multiple onchange={picked} />
    </div>
    <ul class="grid">
      {#each queue as item (item.key)}
        <UploadItem file={item.file} fields={item.fields} />
      {/each}
    </ul>
  {:else}
    <p class="notice panel">You cannot add documents.</p>
  {/if}
</Page>
