<!-- Provenance: adapted from OpenSuite's lib/components/portal/QueryBar.svelte (commit 4752f1a). -->
<script lang="ts">
  import { resolve } from '$app/paths';
  import Icon from '#lib/components/ui/Icon.svelte';
  import { MAX_QUERY_CHARS, toParams, type Filters } from '#lib/library/query.ts';

  let {
    mode,
    filters,
    switcher = true
  }: { mode: 'search' | 'ask'; filters: Filters; switcher?: boolean } = $props();

  const hidden = $derived([...toParams({ ...filters, q: undefined })]);
  const params = $derived(toParams(filters).toString());
  const label = $derived(
    mode === 'ask' ? 'Ask your documents a question' : 'Search your documents'
  );
</script>

<div class="mb-4 flex flex-wrap items-center gap-2">
  <!-- A plain GET form: the address bar holds the search, with or without script. -->
  <form
    class="flex min-w-0 flex-1 basis-80 gap-2"
    action={mode === 'ask' ? resolve('/ask') : resolve('/search')}
    role="search"
  >
    <div class="relative min-w-0 flex-1">
      <Icon
        name={mode === 'ask' ? 'message-square-text' : 'search'}
        class="pointer-events-none absolute top-1/2 left-2.5 -translate-y-1/2 text-fg-3"
      />
      <label class="sr-only" for="q">{label}</label>
      <input
        id="q"
        class="input pl-8"
        name="q"
        type="search"
        value={filters.q ?? ''}
        maxlength={MAX_QUERY_CHARS}
        placeholder={label}
        autocomplete="off"
        required
      />
    </div>
    {#each hidden as [name, value] (name)}
      <input type="hidden" {name} {value} />
    {/each}
    <button class="btn btn-primary">{mode === 'ask' ? 'Ask' : 'Search'}</button>
  </form>

  {#if switcher}
    <div
      class="inline-flex gap-0.5 rounded-control border border-line-strong bg-surface-2 p-0.5"
      role="group"
      aria-label="Search or ask"
    >
      {#each [['search', 'Search'] as const, ['ask', 'Ask'] as const] as [to, name] (to)}
        <a
          href={resolve(`/${to}?${params}`)}
          aria-current={mode === to ? 'page' : undefined}
          class="inline-flex h-7 items-center rounded-chip px-2.5 text-control pointer-coarse:h-11 {mode ===
          to
            ? 'bg-accent-soft text-accent-text'
            : 'text-fg-2 hover:bg-surface-3 hover:text-fg-1'}"
        >
          {name}
        </a>
      {/each}
    </div>
  {/if}
</div>
