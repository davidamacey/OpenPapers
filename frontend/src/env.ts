import { defineEnvVars } from '@sveltejs/kit/env';

// Read when the server runs. Unset is allowed: each reader has its own default.
const optional = (value: string | undefined) => value;

export const variables = defineEnvVars({
  OPENPAPERS_API_URL: { schema: optional, description: 'Where the API answers.' },
  OPENPAPERS_SIGNOUT_URL: {
    schema: optional,
    description: "Behind the gate, where Sign out leads: the gate's own sign-out."
  }
});
