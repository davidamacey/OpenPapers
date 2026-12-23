<!--
  Provenance: copied from OpenAudio's frontend/src/lib/components/Announcer.svelte.
  A live region has to exist before its text changes. A modal dialog makes the rest of the page
  inert, so each dialog carries its own.
-->
<script lang="ts">
  import { announcer } from '#lib/announce.svelte.ts';
</script>

<p class="sr-only" role="status">{announcer.text}</p>
