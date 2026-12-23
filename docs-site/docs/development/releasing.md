---
sidebar_position: 6
---

# Releasing

1. Run `scripts/wave.sh all` on the commit to be released.
2. Update `CHANGELOG.md` and `VERSION`.
3. Build and scan without pushing:

   ```bash
   scripts/release/build_push.sh --no-push
   ```

4. Tag with an annotated tag (`git tag -a`), then run `scripts/release/build_push.sh`. It builds the
   three images, scans each and pushes only if all pass.

The scan fails on HIGH and CRITICAL findings; an accepted one goes in
`scripts/release/trivy-allowlist.txt` with its reason.
