<script lang="ts">
  import type { Rotation } from './boxes';

  let {
    src,
    title,
    zoom,
    rotation
  }: { src: string; title: string; zoom: number; rotation: Rotation } = $props();
</script>

<div class="frame">
  <img {src} alt={title} style="width:{zoom * 100}%;transform:rotate({rotation}deg)" />
</div>

<style>
  .frame {
    max-height: 80vh;
    overflow: auto;
  }

  img {
    display: block;
    margin: 0 auto;
  }
</style>
