<!-- The filters as links, one row a group: the address holds them, with or without script. -->
<script lang="ts">
  import { resolve } from '$app/paths';
  import { toParams, withFilter, type FilterName, type Filters } from './query';

  let {
    path,
    filters,
    groups
  }: {
    path: '/' | '/search';
    filters: Filters;
    groups: {
      name: FilterName;
      label: string;
      options: { value: string; label: string; count?: number }[];
    }[];
  } = $props();

  const href = (name: FilterName, value: string) =>
    `${path}?${toParams(withFilter(filters, name, value))}` as const;
</script>

<div class="mb-4 flex flex-col gap-1.5">
  {#each groups as group (group.name)}
    {#if group.options.length}
      <div class="flex flex-wrap items-center gap-1.5" role="group" aria-label={group.label}>
        <span class="w-16 shrink-0 text-meta text-fg-3" aria-hidden="true">{group.label}</span>
        {#each group.options as option (option.value)}
          <a
            class="btn-sm"
            href={resolve(href(group.name, option.value))}
            aria-current={filters[group.name] === option.value ? 'true' : undefined}
          >
            {option.label}
            {#if option.count !== undefined}
              <span class="text-caption text-fg-3 tabular-nums">{option.count}</span>
            {/if}
          </a>
        {/each}
      </div>
    {/if}
  {/each}
</div>
