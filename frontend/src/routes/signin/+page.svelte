<script lang="ts">
  import Page from '#lib/components/Page.svelte';

  let { data, form } = $props();
</script>

<Page title="Sign in">
  <form class="panel stack narrow" method="POST" action="?/signin">
    <input type="hidden" name="next" value={data.next} />
    <label for="login">Name</label>
    <input id="login" name="login" autocomplete="username" value={form?.login ?? ''} required />
    <label for="password">Password</label>
    <input id="password" name="password" type="password" autocomplete="current-password" required />
    {#if form?.problem}<p class="problem" role="alert">{form.problem}</p>{/if}
    <button class="chip primary">Sign in</button>
  </form>
</Page>
