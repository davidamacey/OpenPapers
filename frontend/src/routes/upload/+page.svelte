<script lang="ts">
  import type { Visibility } from '#lib/api/types.ts';
  import Page from '#lib/components/Page.svelte';
  import FilePicker from '#lib/components/ui/FilePicker.svelte';
  import { pending } from '#lib/library/pending.svelte.ts';
  import type { UploadFields } from '#lib/library/upload.ts';
  import UploadItem from '#lib/library/UploadItem.svelte';
  import { options, VISIBILITY } from '#lib/words.ts';

  let { data } = $props();

  let tagged = $state<string[]>([]);
  // Empty: the server's default.
  let chosen = $state<Visibility | ''>('');
  let queue = $state<{ key: number; file: File; fields: UploadFields }[]>([]);
  let count = 0;

  // Each file keeps the choice that stood when it was added.
  function add(files: Iterable<File>): void {
    const fields = { visibility: chosen, keepBoth: false, tags: $state.snapshot(tagged) };
    for (const file of files) queue.push({ key: (count += 1), file, fields });
  }

  function picked(files: File[]): void {
    add(files);
  }

  $effect(() => {
    if (pending.length) add(pending.splice(0));
  });
</script>

<Page
  title="Upload"
  description="Add files. Each is read in the background; open it when it is ready."
>
  <div class="surface max-w-xl space-y-4 p-4">
    <div>
      <label class="label" for="visibility">Who can see them</label>
      <select class="select" id="visibility" bind:value={chosen}>
        <option value="">The usual</option>
        {#each options(VISIBILITY) as option (option.value)}
          <option value={option.value}>{option.label}</option>
        {/each}
      </select>
    </div>
    {#if data.tags.length}
      <fieldset>
        <legend class="label">Tags</legend>
        <div class="flex flex-wrap gap-x-4">
          {#each data.tags as tag (tag.id)}
            <label class="flex min-h-8 items-center gap-2 text-body">
              <input type="checkbox" value={tag.id} bind:group={tagged} />
              {tag.name}
            </label>
          {/each}
        </div>
      </fieldset>
    {/if}
    <FilePicker
      label="Files (or drop them anywhere on the page)"
      buttonLabel="Choose files"
      multiple
      onchange={picked}
    />
  </div>
  {#if queue.length}
    <ul class="card-grid mt-4">
      {#each queue as item (item.key)}
        <UploadItem file={item.file} fields={item.fields} />
      {/each}
    </ul>
  {/if}
</Page>
