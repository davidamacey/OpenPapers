<script lang="ts">
  import type { ShareList } from '#lib/api/types.ts';
  import Icon from '#lib/components/ui/Icon.svelte';
  import { options, PERMISSION, TEAM } from '#lib/words.ts';

  let { shares, canLink, link }: { shares: ShareList; canLink: boolean; link: string | null } =
    $props();

  const grantees = $derived([
    ...options(TEAM).map(({ value, label }) => ({ value: `team:${value}`, label })),
    ...shares.people.map(({ id, name }) => ({ value: `person:${id}`, label: name }))
  ]);
  const current = $derived(
    shares.items.map((share) => ({
      grantee: share.team ? `team:${share.team}` : `person:${share.person?.id}`,
      name: share.team ? TEAM[share.team] : (share.person?.name ?? ''),
      permission: PERMISSION[share.permission]
    }))
  );
</script>

{#if current.length}
  <ul class="divide-y divide-line">
    {#each current as share (share.grantee)}
      <li class="flex items-center justify-between gap-2 py-1.5 text-body">
        <span class="min-w-0 break-words">
          {share.name} <span class="text-meta text-fg-3">· {share.permission}</span>
        </span>
        <form method="POST" action="?/unshare">
          <input type="hidden" name="grantee" value={share.grantee} />
          <button class="btn-sm">Remove</button>
        </form>
      </li>
    {/each}
  </ul>
{/if}

<form method="POST" action="?/share" class="space-y-3">
  <div>
    <label class="label" for="grantee">Share with</label>
    <select class="select" id="grantee" name="grantee" required>
      {#each grantees as option (option.value)}
        <option value={option.value}>{option.label}</option>
      {/each}
    </select>
  </div>
  <div>
    <label class="label" for="permission">May</label>
    <select class="select" id="permission" name="permission">
      {#each options(PERMISSION) as option (option.value)}
        <option value={option.value}>{option.label}</option>
      {/each}
    </select>
  </div>
  <button class="btn btn-primary"><Icon name="share-2" /> Share</button>
</form>

{#if canLink}
  <form method="POST" action="?/link" class="space-y-3 border-t border-line pt-4">
    <h2 class="text-control font-semibold">Link for somebody outside</h2>
    <div>
      <label class="label" for="days">Works for this many days</label>
      <input
        class="input"
        id="days"
        name="days"
        type="number"
        min="1"
        max="90"
        value="7"
        required
      />
    </div>
    <div>
      <label class="label" for="passphrase">Passphrase (optional)</label>
      <input
        class="input"
        id="passphrase"
        name="passphrase"
        type="password"
        autocomplete="new-password"
      />
    </div>
    <div>
      <label class="label" for="max">Times it may be opened (optional)</label>
      <input class="input" id="max" name="max_uses" type="number" min="1" />
    </div>
    <label class="flex min-h-8 items-center gap-2 text-body">
      <input type="checkbox" name="download" /> Allow download
    </label>
    <button class="btn"><Icon name="link-2" /> Make a link</button>
    {#if link}
      <div class="space-y-1 rounded-card border border-success-line bg-success-soft p-3">
        <p class="text-meta text-success-text" role="status">Copy it now, it is not shown again:</p>
        <output class="block font-mono text-meta break-all select-all">{link}</output>
      </div>
    {/if}
  </form>
{/if}
