<!-- Provenance: copied from OpenAudio's frontend/src/lib/components/ui/Icon.svelte. -->
<script lang="ts">
  import { ICONS, type IconName } from './iconRegistry';

  let {
    name,
    size = 16,
    class: className = ''
  }: { name: IconName; size?: number; class?: string } = $props();
  const Glyph = $derived(ICONS[name]);
</script>

<Glyph {size} class="shrink-0 {className}" aria-hidden="true" />
