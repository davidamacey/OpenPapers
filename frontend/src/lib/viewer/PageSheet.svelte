<!-- One page image, turned as asked, with boxes drawn over it at any size. -->
<script lang="ts">
  import { boxStyle, rotateBox, type Box, type Rotation } from './boxes';

  let {
    src,
    label,
    widthPt,
    heightPt,
    rotation = 0,
    boxes = []
  }: {
    src: string;
    label: string;
    widthPt: number;
    heightPt: number;
    rotation?: Rotation;
    boxes?: Box[];
  } = $props();

  const turned = $derived(rotation === 90 || rotation === 270);
  const ratio = $derived(turned ? heightPt / widthPt : widthPt / heightPt);
  // A quarter turn swaps the image's sides inside the frame.
  const size = $derived(turned ? `width:${100 / ratio}%;height:${100 * ratio}%` : '');
</script>

<div class="sheet" style="aspect-ratio:{ratio}">
  <img
    {src}
    alt={label}
    loading="lazy"
    style="{size};transform:translate(-50%,-50%) rotate({rotation}deg)"
  />
  {#each boxes as box, index (index)}
    <span class="box" style={boxStyle(rotateBox(box, rotation))}></span>
  {/each}
</div>

<style>
  .sheet {
    position: relative;
    width: 100%;
    overflow: hidden;
    background: var(--color-paper);
  }

  img {
    position: absolute;
    top: 50%;
    left: 50%;
    width: 100%;
    height: 100%;
  }

  .box {
    position: absolute;
    background: var(--color-cite);
    outline: 1px solid var(--color-cite-line);
  }
</style>
