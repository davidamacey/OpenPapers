<!-- Provenance: the layout is OpenAudio's frontend/src/lib/components/shell/AboutDialog.svelte. -->
<script lang="ts">
  import Modal from '../Modal.svelte';
  import type { IconName } from '../ui/iconRegistry';
  import Icon from '../ui/Icon.svelte';

  let { onclose }: { onclose: () => void } = $props();

  const STEPS: { name: string; text: string; icon: IconName }[] = [
    {
      name: 'Add',
      icon: 'upload',
      text: 'Upload, drop a file, or let a folder or mailbox fill in.'
    },
    { name: 'Read', icon: 'file-text', text: 'Every page is read, scans too, on this server.' },
    { name: 'Find', icon: 'search', text: 'Search the words, with the place on the page.' },
    { name: 'Ask', icon: 'message-square-text', text: 'Answers that cite a page and a region.' },
    { name: 'Share', icon: 'share-2', text: 'With the family, or by a link that ends.' }
  ];
</script>

<Modal title="About OpenPapers" wide {onclose}>
  <div class="space-y-5 text-body text-fg-2">
    <div class="flex items-center gap-4 rounded-card border border-accent-line bg-accent-soft p-4">
      <img src="/favicon.svg" alt="" class="size-14 shrink-0" />
      <div>
        <p class="text-title font-semibold text-fg-1">The household's documents</p>
        <p>Store, view, share, search and ask, on your own server.</p>
      </div>
    </div>

    <section class="space-y-2">
      <h3 class="font-semibold text-fg-1">How it works</h3>
      <ol class="grid gap-2 sm:grid-cols-5">
        {#each STEPS as step, i (step.name)}
          <li class="rounded-card border border-line bg-surface-2 p-3">
            <div class="mb-2 flex items-center justify-between text-accent-text">
              <Icon name={step.icon} size={20} />
              <span class="text-meta text-fg-3 tabular-nums">{i + 1}</span>
            </div>
            <p class="font-medium text-fg-1">{step.name}</p>
            <p class="text-meta text-fg-3">{step.text}</p>
          </li>
        {/each}
      </ol>
    </section>

    <p class="border-t border-line pt-3 text-meta text-fg-3">
      OpenPapers {__APP_VERSION__} is licensed AGPL-3.0-or-later. Interface styling from OpenAudio, OpenSpeakers
      and Cropwright (AGPL-3.0). Icons by Lucide (ISC). Fonts Inter and JetBrains Mono (OFL-1.1). PDF.js
      (Apache-2.0) draws the pages.
    </p>
  </div>
</Modal>
