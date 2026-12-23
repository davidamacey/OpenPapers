<script lang="ts">
  import DOMPurify from 'dompurify';
  import { resolve } from '$app/paths';
  import type { Email } from '#lib/api/types.ts';
  import Sandbox from './Sandbox.svelte';

  let { email }: { email: Email } = $props();

  // DOMPurify needs a DOM, so the HTML body appears in the browser only. The sandbox and its
  // policy hold even if something slipped through.
  const html = $derived(
    email.body_html && typeof window !== 'undefined'
      ? DOMPurify.sanitize(email.body_html, {
          FORBID_TAGS: ['form', 'input', 'button', 'meta', 'link', 'base'],
          FORBID_ATTR: ['srcset', 'background']
        })
      : null
  );
</script>

<article class="space-y-3 break-words">
  <dl class="grid grid-cols-[auto_minmax(0,1fr)] gap-x-4 gap-y-1 text-body">
    {#each email.headers as header (header.label)}
      <dt class="text-fg-3">{header.label}</dt>
      <dd>{header.value}</dd>
    {/each}
  </dl>
  {#if html === null}
    <pre class="font-sans text-body whitespace-pre-wrap">{email.body_text}</pre>
  {:else}
    <Sandbox {html} title="Message" />
  {/if}
  {#if email.attachments.length}
    <h2 class="label">Attachments</h2>
    <ul class="space-y-1 text-body">
      {#each email.attachments as attachment (attachment.id)}
        <li>
          <a class="text-accent-text underline" href={resolve('/d/[id]', { id: attachment.id })}>
            {attachment.filename}
          </a>
        </li>
      {/each}
    </ul>
  {/if}
</article>
