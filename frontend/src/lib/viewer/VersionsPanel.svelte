<!-- The contents the document has held, and a new one for who may edit it. -->
<script lang="ts">
  import { invalidateAll } from '$app/navigation';
  import type { Version, VersionList } from '#lib/api/types.ts';
  import LoadMore from '#lib/library/LoadMore.svelte';
  import { uploadVersion } from '#lib/library/upload.ts';
  import { dayOf, sizeOf } from '#lib/words.ts';

  let { id, canEdit, first }: { id: string; canEdit: boolean; first: VersionList | null } =
    $props();

  let sent = $state<number | null>(null);
  let problem = $state<string | null>(null);

  async function picked(event: Event): Promise<void> {
    const input = event.currentTarget as HTMLInputElement;
    const file = input.files?.[0];
    input.value = '';
    if (!file) return;
    problem = null;
    sent = 0;
    const result = await uploadVersion(id, file, (share) => (sent = share));
    sent = null;
    if (result.outcome === 'accepted') await invalidateAll();
    else problem = result.message;
  }
</script>

<h2>Versions</h2>
<LoadMore
  first={first?.items ?? []}
  cursor={first?.next_cursor ?? null}
  url="/v1/documents/{id}/versions"
  items={(answer: VersionList) => answer.items}
>
  {#snippet list(shown: Version[])}
    <ul>
      {#each shown as version (version.id)}
        <li>
          {version.version_no}. {version.filename} · {dayOf(version.created_at)} ·
          {sizeOf(version.size_bytes)}
          {#if version.current}<strong>(current)</strong>{/if}
        </li>
      {/each}
    </ul>
  {/snippet}
</LoadMore>

{#if canEdit}
  <label for="version">Add a new version</label>
  <input id="version" type="file" onchange={picked} disabled={sent !== null} />
  {#if sent !== null}<progress max="1" value={sent} aria-label="Sent"></progress>{/if}
  {#if problem}<p class="problem" role="alert">{problem}</p>{/if}
{/if}

<style>
  h2 {
    font-size: 1rem;
  }

  ul {
    padding: 0;
    list-style: none;
    overflow-wrap: anywhere;
  }

  input,
  progress {
    display: block;
    max-width: 100%;
    margin-block: 0.4rem 0.75rem;
  }
</style>
