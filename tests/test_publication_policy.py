import hashlib
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from publication_policy import exact_tag_binding, release_for_tag, verified_draft_id
from release_receipt import verify_metadata


class PublicationPolicyTests(unittest.TestCase):
    def test_verified_missing_tag_is_distinct_from_api_error(self):
        self.assertEqual(exact_tag_binding("[]", "refs/tags/demo-abc"), "absent")
        with self.assertRaises(json.JSONDecodeError):
            exact_tag_binding("service unavailable", "refs/tags/demo-abc")
        with self.assertRaises(ValueError):
            exact_tag_binding("[{}]", "refs/tags/demo-abc")

    def test_only_exact_immutable_tag_binding_matches(self):
        sha = "a" * 40
        refs = json.dumps([
            {"ref": "refs/tags/demo-abc-extra", "object": {"type": "commit", "sha": "b" * 40}},
            {"ref": "refs/tags/demo-abc", "object": {"type": "commit", "sha": sha}},
        ])
        self.assertEqual(exact_tag_binding(refs, "refs/tags/demo-abc"), sha)
        self.assertEqual(exact_tag_binding(refs, "refs/tags/demo-abc-missing"), "absent")
        with self.assertRaises(ValueError):
            exact_tag_binding(json.dumps([{"ref": "refs/tags/demo-abc", "object": {"type": "tag", "sha": sha}}]), "refs/tags/demo-abc")

    def test_artifact_id_and_digest_are_bound_to_exact_run_and_attempt(self):
        sha = "c" * 40
        digest = hashlib.sha256(b"synthetic archive").hexdigest()
        env = {
            "GITHUB_SHA": sha, "GITHUB_RUN_ATTEMPT": "2", "GITHUB_RUN_ID": "41",
            "GITHUB_REPOSITORY_ID": "7", "ARTIFACT_ID": "9", "ARTIFACT_DIGEST": digest,
        }
        receipt = {
            "id": 9, "digest": "sha256:" + digest,
            "name": f"runspindle-presentation-{sha}-attempt-2", "expired": False,
            "workflow_run": {"id": 41, "head_sha": sha, "head_branch": "main", "repository_id": 7, "head_repository_id": 7},
        }
        verify_metadata(receipt, env)
        for key, value in {
            "id": 10, "digest": "sha256:" + "0" * 64, "expired": True,
            "name": f"runspindle-presentation-{sha}-attempt-1", "workflow_run": None,
        }.items():
            with self.subTest(key=key), self.assertRaises(ValueError):
                verify_metadata({**receipt, key: value}, env)
        for key, value in {
            "id": 42, "head_sha": "b" * 40, "head_branch": "ci/test",
            "repository_id": 8, "head_repository_id": 8,
        }.items():
            with self.subTest(run_key=key), self.assertRaises(ValueError):
                verify_metadata({**receipt, "workflow_run": {**receipt["workflow_run"], key: value}}, env)

    def test_release_lookup_checks_every_page_and_rejects_ambiguity(self):
        release = {"tag_name": "demo-a"}
        pages = [[{"tag_name": "demo-a-extra"}], [release]]
        self.assertIs(release_for_tag(pages, "demo-a"), release)
        self.assertIsNone(release_for_tag([[]], "demo-a"))
        for invalid in ([], {}, [[{}]], [release], pages + [[release]]):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                release_for_tag(invalid, "demo-a")

    def test_only_this_attempt_with_exact_uploaded_digests_can_be_promoted(self):
        notes = "commit " + "c" * 40 + ", attempt 2, artifact 9"
        asset = {"name": "presentation.zip", "state": "uploaded", "digest": "sha256:" + "a" * 64}
        reel = {**asset, "name": "combined-reel.mp4", "digest": "sha256:" + "b" * 64}
        expected = {a["name"]: a["digest"] for a in (asset, reel)}
        draft = {"id": 17, "draft": True, "prerelease": True,
                 "body": notes, "assets": [reel, asset]}
        self.assertEqual(verified_draft_id(draft, notes, expected), 17)
        for change in (
            {"id": True}, {"id": 0}, {"draft": False}, {"prerelease": False},
            {"body": "attempt 1, artifact 8"},
            {"assets": [asset]}, {"assets": [asset, asset]}, {"assets": [asset, reel, reel]},
            {"assets": [asset, {**reel, "state": "starter"}]},
            {"assets": [asset, {**reel, "name": "unexpected"}]},
            {"assets": [asset, {**reel, "digest": None}]},
            {"assets": [asset, {**reel, "digest": asset["digest"]}]},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                verified_draft_id({**draft, **change}, notes, expected)

    def test_publisher_is_separate_and_opt_in(self):
        workflow = (ROOT / ".github/workflows/fixtures.yml").read_text()
        verify, publish = workflow.split("  publish-presentation:", 1)
        self.assertIn("on:\n  push:\n    branches: [main, 'ci/*']\npermissions:", verify)
        self.assertIn("permissions:\n  contents: read\n", verify)
        self.assertNotIn("contents: write", verify)
        self.assertIn("runspindle-strix-direct-{0}-{1}-verify", verify)
        self.assertIn("runspindle-presentation-${{ github.sha }}-attempt-${{ github.run_attempt }}", verify)
        self.assertIn("    needs: verify\n", publish)
        self.assertIn("    if: needs.verify.result == 'success' && github.event_name == 'push' && "
                      "github.ref == 'refs/heads/main' && vars.DEMO_RELEASE_ENABLED == 'true'\n", publish)
        self.assertIn("    runs-on: ubuntu-24.04\n    environment: demo-presentation-release\n", publish)
        self.assertIn("      actions: read\n      contents: write\n", publish)
        self.assertIn("ref: ${{ github.sha }}\n          persist-credentials: false", publish)
        for output in ("artifact-id", "artifact-digest"):
            self.assertIn("steps.presentation.outputs." + output, verify)
            self.assertIn("needs.verify.outputs." + output, publish)

    def test_partial_upload_is_not_promoted_by_this_design(self):
        workflow = (ROOT / ".github/workflows/fixtures.yml").read_text()
        publish = workflow.split("  publish-presentation:", 1)[1]
        ordered = [
            "set -euo pipefail", "release_receipt.py metadata", "release_receipt.py archive",
            '"$RUNNER_TEMP/demo-assets.json"', "set -euo pipefail", "gh api --paginate --slurp",
            'publication_policy.py require-absent "$tag"', '          assert_tag_binding\n',
            'gh release create "$tag"', "--verify-tag --draft --prerelease",
            'publication_policy.py draft-id "$tag" "$notes" "$RUNNER_TEMP/demo-assets.json"',
            '          assert_tag_binding\n',
            'gh api --method PATCH "repos/$GITHUB_REPOSITORY/releases/$release_id" -F draft=false',
            '          assert_tag_binding\n',
        ]
        offset = 0
        for marker in ordered:
            offset = publish.index(marker, offset) + len(marker)
        self.assertNotIn("gh release edit", publish)
        handoff = (ROOT / "docs/PRESENTATION_RELEASE.md").read_text()
        self.assertIn("Automatic resume of a partial release is intentionally unsupported", handoff)


if __name__ == "__main__":
    unittest.main()
