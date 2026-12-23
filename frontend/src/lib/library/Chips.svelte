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

{#each groups as group (group.name)}
  {#if group.options.length}
    <div class="row group" role="group" aria-label={group.label}>
      {#each group.options as option (option.value)}
        <a
          class="chip"
          href={resolve(href(group.name, option.value))}
          aria-current={filters[group.name] === option.value ? 'true' : undefined}
        >
          {option.label}
          {#if option.count !== undefined}<span class="soft">{option.count}</span>{/if}
        </a>
      {/each}
    </div>
  {/if}
{/each}

<style>
  .group {
    margin-top: 0.6rem;
  }
</style>
