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
   four images (api, web, postgres, gotenberg), scans each and pushes only if all pass.

The scan fails on HIGH and CRITICAL findings that have a published fix. A finding with no fixed
version yet (common in Debian base packages) is left out until its fix ships, and then fails the
scan; `scripts/release/trivy_gate.sh --include-unfixed` shows them all. An accepted finding goes in
`scripts/release/trivy-allowlist.txt` as `CVE-ID exp:YYYY-MM-DD # reason`, 90 days at most; an
expired line fails the scan until it is reviewed.

Gotenberg is built from `docker/gotenberg/Dockerfile`: the pinned release plus Debian's security
updates. When a Gotenberg release carries them, bump the pinned digest there.
