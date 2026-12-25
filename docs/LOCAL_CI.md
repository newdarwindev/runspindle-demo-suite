# Local CI routing and prerequisites

Pushes to `main` and `ci/*` trigger fixture verification. There is no pull request or manual dispatch trigger. Keep untrusted code off both branch patterns. The disposable Strix job uses the label `runspindle-strix-direct-<run_id>-<run_attempt>-verify` with read-only repository permissions. Concurrency is grouped by ref, so different refs can run concurrently.

Only a successful `main` push can reach the opt-in [presentation publisher](PRESENTATION_RELEASE.md). It runs separately on GitHub-hosted Ubuntu with its own environment gate. Strix only produces the Actions artifact. Historical releases stay unchanged.

## Required owner setup before local execution

The original fleet inspection did not find `runspindle-demo-suite`. Confirm current enrollment before use. Any enrollment must go through the owner's approved fleet process. The agent must not enable a persistent demo controller/service itself.

The disposable Ubuntu 24.04 guest must provide Python3, Node/npm, Git, curl, ffmpeg/ffprobe, and the pinned Playwright Chromium's system libraries. The original guest preparation review established only basic language and Git tools. Verify media and browser prerequisites separately. Ordinary job users have no sudo. Provision dependencies through the owner's approved guest-image process, not by modifying the physical host from CI.

The job uses a prepared npm cache for offline installation and a prepared Playwright browser directory. Approved guest egress must support GitHub checkout, any required submodule fallback and Actions artifact upload. Strix needs no release upload access. The inspected egress policy did not establish npm registry or Playwright CDN access. Network/security changes need their own applicable approval. Do not bypass the egress policy or disable browser sandboxing.

## Verification and limitations

Workflow routing is not evidence that a runner accepted or passed a job. Check the actual Actions job runner identity and result after owner setup. The job fails visibly on missing tools or browser prerequisites and uses the prepared npm/browser caches. Existing verified hosted releases remain available as historical evidence, not evidence of local execution.

No new persistent runner service, scheduled job, controller, credentials or network rule is created by this repository change. Pending local jobs require owner provisioning; do not repeatedly enqueue replacements to work around missing enrollment.
