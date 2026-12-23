<script lang="ts">
  import { ORIGINALS } from '#lib/words.ts';

  let { purge }: { purge: boolean } = $props();
</script>

<form method="POST" action="?/originals" class="panel stack narrow">
  <label>
    <input
      type="checkbox"
      name="purge_originals"
      checked={purge}
      aria-describedby="originals-note"
    />
    {ORIGINALS.label}
  </label>
  <p id="originals-note" class="soft">{ORIGINALS.note}</p>
  <button class="chip primary">Save</button>
</form>

<style>
  form {
    margin-top: 1rem;
  }

  p {
    margin: 0;
  }
</style>
