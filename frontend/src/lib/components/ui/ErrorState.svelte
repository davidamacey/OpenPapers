<!--
  Provenance: copied from OpenAudio's frontend/src/lib/components/ui/ErrorState.svelte, without its
  retry button: a page here reads again by loading again.
-->
<script lang="ts">
  import Icon from './Icon.svelte';

  let { message }: { message: string } = $props();
</script>

<div
  class="mb-4 flex flex-wrap items-center gap-2 rounded-card border border-danger-line bg-danger-soft p-3"
  role="alert"
>
  <Icon name="triangle-alert" class="text-danger-text" />
  <p class="min-w-0 flex-1 text-body break-words">{message}</p>
</div>
