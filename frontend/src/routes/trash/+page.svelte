<script lang="ts">
  import Page from '#lib/components/Page.svelte';

  let { data, form } = $props();
</script>

<Page title="Trash" problem={data.problem ?? form?.problem}>
  <ul class="grid">
    {#each data.data?.items ?? [] as document (document.id)}
      <li class="panel stack">
        <strong>{document.title}</strong>
        <form method="POST" action="?/restore">
          <input type="hidden" name="id" value={document.id} />
          <button class="chip">Restore</button>
        </form>
      </li>
    {:else}
      <li class="panel stack">The trash is empty.</li>
    {/each}
  </ul>
</Page>
