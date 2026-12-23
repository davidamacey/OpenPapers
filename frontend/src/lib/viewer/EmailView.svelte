<script lang="ts">
  import { resolve } from '$app/paths';
  import type { Email } from '#lib/api/types.ts';

  let { email }: { email: Email } = $props();
</script>

<article class="panel">
  <dl>
    {#each email.headers as header (header.label)}
      <dt>{header.label}</dt>
      <dd>{header.value}</dd>
    {/each}
  </dl>
  <pre>{email.body_text}</pre>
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
