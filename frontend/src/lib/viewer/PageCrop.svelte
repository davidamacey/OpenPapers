<!-- A page image cut to the part around some boxes, with the boxes drawn on it. -->
<script lang="ts">
  import { boxStyle, cropOf, cropStyle, type Box } from './boxes';

  let { src, boxes }: { src: string; boxes: Box[] } = $props();

  const crop = $derived(cropOf(boxes, 0.05));
  // The page's own shape is known once its image is here.
  let shape = $state(1 / Math.SQRT2);
  const ratio = $derived((shape * (crop[2] - crop[0])) / (crop[3] - crop[1]));

  // Listened for in script: an `onload` attribute would render as an inline handler, which the
  // content security policy blocks. The image may also be there before the script is.
  function measure(image: HTMLImageElement) {
    const read = () => {
      if (image.naturalHeight) shape = image.naturalWidth / image.naturalHeight;
    };
    read();
    image.addEventListener('load', read);
    return () => image.removeEventListener('load', read);
  }
</script>

<span class="frame" style="aspect-ratio:{ratio}">
  <span class="sheet" style={cropStyle(crop)}>
    <img {src} alt="" loading="lazy" {@attach measure} />
    {#each boxes as box, index (index)}
      <span class="box" style={boxStyle(box)}></span>
    {/each}
  </span>
</span>

<style>
  .frame {
    position: relative;
    display: block;
    width: 100%;
    max-height: 16rem;
    overflow: hidden;
    border: 1px solid var(--color-line-strong);
    border-radius: var(--radius-control);
    background: var(--color-paper);
  }

  .sheet {
    position: absolute;
    display: block;
  }

  img {
    display: block;
    width: 100%;
  }

  .box {
    position: absolute;
    background: var(--color-cite);
    outline: 1px solid var(--color-cite-line);
  }
</style>
