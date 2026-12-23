import { fail, redirect } from '@sveltejs/kit';
import { safeNext } from '#lib/server/proxy.ts';
import { signIn, signOut } from '#lib/server/session.ts';
import type { Actions, PageServerLoad } from './$types';

export const load: PageServerLoad = ({ url }) => ({ next: safeNext(url.searchParams.get('next')) });

export const actions: Actions = {
  signin: async (event) => {
    const form = await event.request.formData();
    const login = String(form.get('login') ?? '');
    const result = await signIn(event, login, String(form.get('password') ?? ''));
    if (result.ok) redirect(303, safeNext(String(form.get('next') ?? '')));
    return fail(result.status, { problem: result.message, login });
  },
  signout: async (event) => {
    await signOut(event);
    redirect(303, '/signin');
  }
};
