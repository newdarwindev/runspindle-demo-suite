"""Pure checks shared by the guarded publisher and its offline tests."""

from __future__ import annotations

import json
import sys


def exact_tag_binding(response: str, expected_ref: str) -> str:
    """Return the exact ref's commit SHA, or 'absent' for a valid empty match.

    Callers must only pass a successful API response. Transport/API errors must
    remain errors and must never be converted into an empty response.
    """
    refs = json.loads(response)
    if not isinstance(refs, list):
        raise ValueError("Tag lookup response must be a list")
    exact = [item for item in refs if isinstance(item, dict) and item.get("ref") == expected_ref]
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


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] != "tag-binding":
        raise SystemExit("usage: publication_policy.py tag-binding EXACT_REF")
    print(exact_tag_binding(sys.stdin.read(), sys.argv[2]))
