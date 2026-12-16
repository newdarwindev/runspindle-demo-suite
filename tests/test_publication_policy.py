import hashlib
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from publication_policy import exact_tag_binding
from release_receipt import verify_metadata


class PublicationPolicyTests(unittest.TestCase):
    def test_verified_missing_tag_is_distinct_from_api_error(self):
        self.assertEqual(exact_tag_binding("[]", "refs/tags/demo-abc"), "absent")
        with self.assertRaises(json.JSONDecodeError):
            exact_tag_binding("service unavailable", "refs/tags/demo-abc")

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
        receipt["digest"] = "sha256:" + "0" * 64
        with self.assertRaises(ValueError):
            verify_metadata(receipt, env)

    def test_partial_upload_is_not_promoted_by_this_design(self):
        # This design deliberately fails closed; automatic draft resumption is
        # abandoned until existing assets can be verified by digest.
        workflow = (ROOT / ".github/workflows/fixtures.yml").read_text()
        publish = workflow.split("  publish-presentation:", 1)[1]
        upload = publish.index('gh release create "$tag"')
        promote = publish.index('gh release edit "$tag" --draft=false')
        self.assertLess(upload, promote)
        self.assertIn("set -euo pipefail", publish)
        handoff = (ROOT / "docs/PRESENTATION_RELEASE.md").read_text()
        self.assertIn("Automatic resume of a partial release is intentionally unsupported", handoff)


if __name__ == "__main__":
    unittest.main()
