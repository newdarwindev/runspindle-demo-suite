# Presentation release handoff

Strix verifies and records fixtures with the existing read-only runner and proxy policy. It uploads a 30-day Actions artifact with an attempt-qualified name and exposes that artifact's immutable ID and SHA-256. The separate publisher is skipped by default, does not run for pull requests or `ci/*`, and does not send any release traffic through Strix.

Before opting in, the repository owner must approve GitHub-hosted Ubuntu as a release executor and configure `demo-presentation-release` with protected main as the only deployment branch and required reviewers (disable self review, where supported). Do not set repository variable `DEMO_RELEASE_ENABLED=true` until those protections are verified. If required protection is unavailable, leave the variable disabled. Disable the variable to stop further automatic handoffs; do not change the Strix proxy.

The publisher checks the artifact name, ID, repository, producer run, head SHA, attempt, and advertised digest. It hashes the downloaded archive before extracting only known release members, and stages the release as a draft before publishing. A failed asset upload must not promote the draft. Before retrying a tag with a partial draft, inspect that draft manually; never overwrite it blindly. Retry the complete workflow to produce a fresh attempt-qualified artifact, not only the publication job.

This path is for future qualifying executions. Legacy artifacts without an attempt-qualified name must not be fed through this process. An explicitly approved recovery operator can verify a retained legacy package against the exact GitHub artifact receipt before using an approved release environment.
