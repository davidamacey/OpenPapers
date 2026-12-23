<!--
  Provenance: copied from OpenAudio's frontend/src/lib/components/ui/FilePicker.svelte; the field
  is emptied after each pick, so the same file can be picked again.
  A file field, from Cropwright: a styled label opens the browser's own picker and the native
  input stays in the page (visually hidden), so keyboard and assistive technology work.
  https://developer.mozilla.org/en-US/docs/Web/HTML/Reference/Elements/input/file
-->
<script lang="ts">
  import Icon from './Icon.svelte';

  let {
    label,
    buttonLabel = 'Choose file',
    accept,
    multiple = false,
    disabled = false,
    emptyText = 'No file chosen',
    onchange
  }: {
    label: string;
    buttonLabel?: string;
    accept?: string;
    multiple?: boolean;
    disabled?: boolean;
    emptyText?: string;
    onchange: (files: File[]) => void;
  } = $props();

  const uid = $props.id();
  let names = $state<string[]>([]);
  const summary = $derived(
    names.length === 0 ? emptyText : names.length === 1 ? names[0] : `${names.length} files`
  );

  function changed(e: Event & { currentTarget: HTMLInputElement }) {
    const files = Array.from(e.currentTarget.files ?? []);
    names = files.map((f) => f.name);
    e.currentTarget.value = '';
    onchange(files);
  }
</script>

<div class="flex min-w-0 flex-col gap-1">
  <span id="{uid}-label" class="label mb-0">{label}</span>
  <div class="relative flex min-w-0 flex-wrap items-center gap-2">
    <input
      id="{uid}-input"
      class="peer sr-only"
      type="file"
      {accept}
      {multiple}
      {disabled}
      aria-labelledby="{uid}-label {uid}-button"
      aria-describedby="{uid}-name"
      onchange={changed}
    />
    <label
      id="{uid}-button"
      for="{uid}-input"
      class="btn shrink-0 peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-accent {disabled
        ? 'cursor-not-allowed opacity-60'
        : ''}"
    >
      <Icon name="upload" />
      {buttonLabel}
    </label>
    <span id="{uid}-name" class="min-w-0 truncate text-meta text-fg-2" aria-live="polite">
      {summary}
    </span>
  </div>
</div>
