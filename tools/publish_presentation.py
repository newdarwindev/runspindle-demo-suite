#!/usr/bin/env python3
"""Create or complete the SHA-pinned fixture presentation release."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path


def gh(*args: str, capture: bool = False) -> str:
    result = subprocess.run(
        ["gh", *args],
        check=True,
        text=True,
        stdout=subprocess.PIPE if capture else None,
    )
    return result.stdout if capture else ""


def release(tag: str, sha: str) -> dict[str, object]:
    raw = gh(
        "release",
        "view",
        tag,
        "--json",
        "tagName,isPrerelease,body,assets",
        capture=True,
    )
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise RuntimeError("GitHub returned an invalid release record")
    if value.get("tagName") != tag or value.get("isPrerelease") is not True:
        raise RuntimeError("Existing release does not match the expected preview")
    if f"Source commit: {sha}" not in str(value.get("body", "")):
        raise RuntimeError("Existing release is not bound to the expected source commit")
    if not isinstance(value.get("assets"), list):
        raise RuntimeError("GitHub returned an invalid release asset list")
    return value


def main() -> int:
    if len(sys.argv) != 2:
        raise SystemExit("usage: publish_presentation.py PACKAGE_DIR")
    package = Path(sys.argv[1])
    sha = os.environ["GITHUB_SHA"]
    repository = os.environ["GITHUB_REPOSITORY"]
    run_id = os.environ["GITHUB_RUN_ID"]
    if len(sha) != 40 or any(char not in "0123456789abcdef" for char in sha):
        raise RuntimeError("GITHUB_SHA must be a full lowercase commit SHA")
    tag = f"demo-{sha[:12]}"
    assets = [
        package / "workspaces/workspace-tour.mp4",
        package / "workspaces/verification.json",
        package / "presentation.zip",
        package / "gallery-verification.json",
        package / "gallery-verified.png",
    ]
    for reel in (
        package / "presentation-package/combined-reel.mp4",
        package / "presentation-package/combined-reel.webm",
    ):
        if reel.is_file():
            assets.append(reel)
    for asset in assets:
        if not asset.is_file():
            raise RuntimeError(f"Required presentation asset is missing: {asset.name}")

    notes = (
        "Actual browser fixture recordings, fault recovery, evaluation approval/rollback, "
        "gallery playback and independent evidence. Download presentation.zip, extract "
        "and open index.html. Synthetic data and conceptual interface only; upstream "
        "Runspindle does not execute and comparative savings are untested. See repository "
        "docs/STATUS.md for verification scope. Verified CI: "
        f"https://github.com/{repository}/actions/runs/{run_id}\n\nSource commit: {sha}"
    )
    try:
        current = release(tag, sha)
    except subprocess.CalledProcessError:
        # Create the release without assets so a retry can complete a partial upload.
        gh(
            "release",
            "create",
            tag,
            "--target",
            sha,
            "--prerelease",
            "--title",
            f"Verified fixture presentation {sha[:7]}",
            "--notes",
            notes,
        )
        current = release(tag, sha)

    present = {
        item.get("name")
        for item in current["assets"]
        if isinstance(item, dict) and isinstance(item.get("name"), str)
    }
    missing = [asset for asset in assets if asset.name not in present]
    if missing:
        gh("release", "upload", tag, *(str(asset) for asset in missing))

    final = release(tag, sha)
    final_names = {
        item.get("name")
        for item in final["assets"]
        if isinstance(item, dict) and isinstance(item.get("name"), str)
    }
    absent = [asset.name for asset in assets if asset.name not in final_names]
    if absent:
        raise RuntimeError(f"Release is missing assets after upload: {', '.join(absent)}")
    print(f"Verified {len(assets)} release assets for {tag}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
