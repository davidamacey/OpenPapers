<script lang="ts">
  import type { ShareList } from '#lib/api/types.ts';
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

<ul>
  {#each current as share (share.grantee)}
    <li class="row">
      <span>{share.name} · {share.permission}</span>
      <form method="POST" action="?/unshare">
        <input type="hidden" name="grantee" value={share.grantee} />
        <button class="chip">Remove</button>
      </form>
    </li>
  {/each}
</ul>

<form method="POST" action="?/share" class="stack">
  <label for="grantee">Share with</label>
  <select id="grantee" name="grantee" required>
    {#each grantees as option (option.value)}
      <option value={option.value}>{option.label}</option>
    {/each}
  </select>
  <label for="permission">May</label>
  <select id="permission" name="permission">
    {#each options(PERMISSION) as option (option.value)}
      <option value={option.value}>{option.label}</option>
    {/each}
  </select>
  <button class="chip primary">Share</button>
</form>

{#if canLink}
  <form method="POST" action="?/link" class="stack">
    <strong>Link for somebody outside</strong>
    <label for="days">Works for this many days</label>
    <input id="days" name="days" type="number" min="1" max="90" value="7" required />
    <label for="passphrase">Passphrase (optional)</label>
    <input id="passphrase" name="passphrase" type="password" autocomplete="new-password" />
    <label for="max">Times it may be opened (optional)</label>
    <input id="max" name="max_uses" type="number" min="1" />
    <label><input type="checkbox" name="download" /> Allow download</label>
    <button class="chip primary">Make a link</button>
    {#if link}
      <p role="status">Copy it now, it is not shown again:</p>
      <output>{link}</output>
    {/if}
  </form>
{/if}

<style>
  ul {
    padding: 0;
    list-style: none;
  }

  li {
    justify-content: space-between;
  }

  .stack {
    padding: 0 0 1.25rem;
  }

  output {
    overflow-wrap: anywhere;
    user-select: all;
  }
</style>
