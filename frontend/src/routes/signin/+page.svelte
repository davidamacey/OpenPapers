<!-- Provenance: the centred card is OpenCutRoom's frontend/src/routes/login/+page.svelte. -->
<script lang="ts">
  import PageShell from '#lib/components/ui/PageShell.svelte';

  let { data, form } = $props();
</script>

<PageShell title="Sign in">
  <form
    class="surface mx-auto mt-12 flex max-w-sm flex-col gap-3 p-4"
    method="POST"
    action="?/signin"
  >
    <div class="flex items-center gap-2">
      <img src="/favicon.svg" alt="" class="size-6" />
      <h1 class="text-h1 font-semibold">Sign in</h1>
    </div>
    <input type="hidden" name="next" value={data.next} />
    <div>
      <label class="label" for="login">Name</label>
      <input
        class="input"
        id="login"
        name="login"
        autocomplete="username"
        value={form?.login ?? ''}
        required
      />
    </div>
    <div>
      <label class="label" for="password">Password</label>
      <input
        class="input"
        id="password"
        name="password"
        type="password"
        autocomplete="current-password"
        required
      />
    </div>
    {#if form?.problem}<p class="text-meta text-danger-text" role="alert">{form.problem}</p>{/if}
    <button class="btn btn-primary">Sign in</button>
  </form>
</PageShell>
