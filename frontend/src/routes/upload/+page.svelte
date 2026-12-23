<script lang="ts">
  import type { Visibility } from '#lib/api/types.ts';
  import Page from '#lib/components/Page.svelte';
  import { pending } from '#lib/library/pending.svelte.ts';
  import type { UploadFields } from '#lib/library/upload.ts';
  import UploadItem from '#lib/library/UploadItem.svelte';
  import { options, VISIBILITY } from '#lib/words.ts';

  // Empty: the server's default.
  let chosen = $state<Visibility | ''>('');
  let queue = $state<{ key: number; file: File; fields: UploadFields }[]>([]);
  let count = 0;

  // Each file keeps the choice that stood when it was added.
  function add(files: Iterable<File>): void {
    const fields = { visibility: chosen, keepBoth: false };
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
  <div class="panel stack narrow">
    <label for="visibility">Who can see them</label>
    <select id="visibility" bind:value={chosen}>
      <option value="">The usual</option>
      {#each options(VISIBILITY) as option (option.value)}
        <option value={option.value}>{option.label}</option>
      {/each}
    </select>
    <label for="files">Files (or drop them anywhere on the page)</label>
    <input id="files" type="file" multiple onchange={picked} />
  </div>
  <ul class="grid">
    {#each queue as item (item.key)}
      <UploadItem file={item.file} fields={item.fields} />
    {/each}
  </ul>
</Page>
