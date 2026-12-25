"""Pure checks shared by the guarded publisher and its offline tests."""

from __future__ import annotations

import json
from pathlib import Path
import re
import sys


def exact_tag_binding(response: str, expected_ref: str) -> str:
    """Return the exact ref's commit SHA, or 'absent' for a valid empty match.

    Callers must only pass a successful API response. Transport/API errors must
    remain errors and must never be converted into an empty response.
    """
    refs = json.loads(response)
    if not isinstance(refs, list):
        raise ValueError("Tag lookup response must be a list")
    if any(not isinstance(item, dict) or not isinstance(item.get("ref"), str) for item in refs):
        raise ValueError("Invalid tag lookup entry")
    exact = [item for item in refs if item["ref"] == expected_ref]
    if not exact:
        return "absent"
    if len(exact) != 1:
        raise ValueError("Tag ref is ambiguous")
    obj = exact[0].get("object")
    if not isinstance(obj, dict) or obj.get("type") != "commit":
        raise ValueError("Tag must be a lightweight commit ref")
    sha = obj.get("sha")
    if not isinstance(sha, str) or len(sha) != 40 or any(c not in "0123456789abcdef" for c in sha):
        raise ValueError("Tag ref has an invalid commit SHA")
    return sha


def release_for_tag(pages, tag):
    """Read all pages from gh api --paginate --slurp, including drafts."""
    if not isinstance(pages, list) or not pages or not all(isinstance(page, list) for page in pages):
        raise ValueError("Expected paginated release list")
    match = None
    for page in pages:
        for release in page:
            if not isinstance(release, dict) or not isinstance(release.get("tag_name"), str):
                raise ValueError("Invalid release lookup entry")
            if release["tag_name"] == tag:
                if match is not None:
                    raise ValueError("Ambiguous release tag")
                match = release
    return match


def verified_draft_id(release, notes, expected):
    """Bind promotion to the staged attempt and every verified local asset."""
    if not (
        release and release.get("draft") is True and release.get("prerelease") is True
        and release.get("body") == notes
        and type(release.get("id")) is int and release["id"] > 0
    ):
        raise ValueError("Expected this attempt's prerelease draft")
    assets = release.get("assets")
    if not expected or not isinstance(assets, list) or len(assets) != len(expected):
        raise ValueError("Incomplete or unexpected release assets")
    uploaded = {}
    for asset in assets:
        name = asset.get("name")
        if asset.get("state") != "uploaded" or name in uploaded:
            raise ValueError("Incomplete or duplicated release asset")
        uploaded[name] = asset.get("digest")
    if uploaded != expected or not all(re.fullmatch(r"sha256:[0-9a-f]{64}", d) for d in expected.values()):
        raise ValueError("Release asset digests differ from the verified archive")
    return release["id"]


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "tag-binding":
        print(exact_tag_binding(sys.stdin.read(), sys.argv[2]))
    elif len(sys.argv) == 3 and sys.argv[1] == "require-absent":
        if release_for_tag(json.load(sys.stdin), sys.argv[2]) is not None:
            raise SystemExit("Release or draft already exists; inspect before retrying")
    elif len(sys.argv) == 5 and sys.argv[1] == "draft-id":
        release = release_for_tag(json.load(sys.stdin), sys.argv[2])
        expected = json.loads(Path(sys.argv[4]).read_text())
        print(verified_draft_id(release, sys.argv[3], expected))
    else:
        raise SystemExit("Expected tag-binding, require-absent or draft-id and arguments")
