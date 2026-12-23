<!-- The contents the document has held, and a new one for who may edit it. -->
<script lang="ts">
  import { invalidateAll } from '$app/navigation';
  import type { Version, VersionList } from '#lib/api/types.ts';
  import FilePicker from '#lib/components/ui/FilePicker.svelte';
  import LoadMore from '#lib/library/LoadMore.svelte';
  import { uploadVersion } from '#lib/library/upload.ts';
  import { dayOf, sizeOf } from '#lib/words.ts';

  let { id, canEdit, first }: { id: string; canEdit: boolean; first: VersionList | null } =
    $props();

  let sent = $state<number | null>(null);
  let problem = $state<string | null>(null);

  async function picked(files: File[]): Promise<void> {
    const file = files[0];
    if (!file) return;
    problem = null;
    sent = 0;
    const result = await uploadVersion(id, file, (share) => (sent = share));
    sent = null;
    if (result.outcome === 'accepted') await invalidateAll();
    else problem = result.message;
  }
</script>

<section class="space-y-2 border-t border-line pt-4">
  <h2 class="label">Versions</h2>
  <LoadMore
    first={first?.items ?? []}
    cursor={first?.next_cursor ?? null}
    url="/v1/documents/{id}/versions"
    items={(answer: VersionList) => answer.items}
  >
    {#snippet list(shown: Version[])}
      <ul class="space-y-1 text-body break-words">
        {#each shown as version (version.id)}
          <li>
            <span class="tabular-nums">{version.version_no}.</span>
            {version.filename}
            <span class="text-meta text-fg-3">
              · {dayOf(version.created_at)} · {sizeOf(version.size_bytes)}
            </span>
            {#if version.current}<span class="chip chip-accent">current</span>{/if}
          </li>
        {/each}
      </ul>
    {/snippet}
  </LoadMore>

  {#if canEdit}
    <FilePicker label="Add a new version" onchange={picked} disabled={sent !== null} />
    {#if sent !== null}<progress class="progress" max="1" value={sent} aria-label="Sent"
      ></progress>{/if}
    {#if problem}<p class="text-meta text-danger-text" role="alert">{problem}</p>{/if}
  {/if}
</section>
