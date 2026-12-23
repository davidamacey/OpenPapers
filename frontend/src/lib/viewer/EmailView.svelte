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

<article class="panel">
  <dl>
    {#each email.headers as header (header.label)}
      <dt>{header.label}</dt>
      <dd>{header.value}</dd>
    {/each}
  </dl>
  {#if html === null}
    <pre>{email.body_text}</pre>
  {:else}
    <Sandbox {html} title="Message" />
  {/if}
  {#if email.attachments.length}
    <h2>Attachments</h2>
    <ul>
      {#each email.attachments as attachment (attachment.id)}
        <li><a href={resolve('/d/[id]', { id: attachment.id })}>{attachment.filename}</a></li>
      {/each}
    </ul>
  {/if}
</article>

<style>
  article {
    padding: 1rem;
    overflow-wrap: anywhere;
  }

  dl {
    display: grid;
    grid-template-columns: auto 1fr;
    gap: 0.25rem 1rem;
  }

  dt {
    color: var(--soft);
  }

  dd {
    margin: 0;
  }

  pre {
    white-space: pre-wrap;
    font: inherit;
  }

  h2 {
    font-size: 1rem;
  }

  a {
    color: var(--accent);
  }
</style>
