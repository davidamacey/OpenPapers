---
sidebar_position: 3
---

# First run

There is no open registration. Somebody with access to the server makes each account:

```bash
docker compose exec api python scripts/add_person.py --help
```

The command asks for the password; it is never an argument, so it does not land in the shell history.

Open the page (`http://127.0.0.1:5873` unless you changed it), sign in and
[upload a document](../using/upload.md). Signing in is refused when the address in the browser is not
the one in `ORIGIN`.
