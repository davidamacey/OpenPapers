<!-- A page of the app: OpenAudio's PageShell and PageHeader, and the server's problem under them. -->
<script lang="ts">
  import type { Snippet } from 'svelte';
  import ErrorState from './ui/ErrorState.svelte';
  import PageHeader from './ui/PageHeader.svelte';
  import PageShell from './ui/PageShell.svelte';

  let {
    title,
    description,
    problem = null,
    wide = false,
    actions,
    children
  }: {
    title: string;
    description?: string;
    problem?: string | null;
    wide?: boolean;
    actions?: Snippet;
    children: Snippet;
  } = $props();
</script>

<PageShell {title} {wide}>
  <PageHeader {title} {description} {actions} />
  {#if problem}<ErrorState message={problem} />{/if}
  {@render children()}
</PageShell>
