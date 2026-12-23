<script lang="ts">
  import Panzoom, { type PanzoomObject } from '@panzoom/panzoom';
  import type { Rotation } from './boxes';

  let {
    src,
    title,
    zoom,
    rotation
  }: { src: string; title: string; zoom: number; rotation: Rotation } = $props();

  let panzoom = $state.raw<PanzoomObject>();

  function pan(element: HTMLElement) {
    const instance = Panzoom(element, { maxScale: 8, minScale: 0.5 });
    const frame = element.parentElement!;
    frame.addEventListener('wheel', instance.zoomWithWheel);
    panzoom = instance;
    return () => {
      frame.removeEventListener('wheel', instance.zoomWithWheel);
      instance.destroy();
    };
  }

  $effect(() => {
    panzoom?.zoom(zoom);
    if (zoom === 1) panzoom?.reset();
  });
</script>

<div class="frame">
  <!-- Panzoom owns this element's transform, so the turn is on the image inside it. -->
  <div {@attach pan}>
    <img {src} alt={title} style="transform:rotate({rotation}deg)" />
  </div>
</div>

<style>
  .frame {
    height: 70vh;
    overflow: hidden;
  }

  img {
    display: block;
    max-width: 100%;
    margin: 0 auto;
  }
</style>
