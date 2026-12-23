<script lang="ts">
  import { ORIGINALS } from '#lib/words.ts';

  let { purge }: { purge: boolean } = $props();
</script>

<form method="POST" action="?/originals" class="surface space-y-3 p-4">
  <h2 class="text-title font-semibold">Original files</h2>
  <label class="flex min-h-8 items-start gap-2 text-body">
    <input
      class="mt-1.5"
      type="checkbox"
      name="purge_originals"
      checked={purge}
      aria-describedby="originals-note"
    />
    {ORIGINALS.label}
  </label>
  <p id="originals-note" class="text-meta text-fg-3">{ORIGINALS.note}</p>
  <button class="btn btn-primary">Save</button>
</form>
