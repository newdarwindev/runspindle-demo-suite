"""Fail-closed validation of the immutable Strix-to-release handoff."""
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import shutil
import sys
import zipfile

REQUIRED = {
    "workspaces/workspace-tour.mp4",
    "workspaces/verification.json",
    "presentation.zip",
    "gallery-verification.json",
    "gallery-verified.png",
}
OPTIONAL = {
    "presentation-package/combined-reel.mp4",
    "presentation-package/combined-reel.webm",
}


def verify_metadata(receipt, env):
    run = receipt.get("workflow_run") or {}
    name = f"runspindle-presentation-{env['GITHUB_SHA']}-attempt-{env['GITHUB_RUN_ATTEMPT']}"
    digest = env["ARTIFACT_DIGEST"]
    if not (
        re.fullmatch(r"[0-9a-f]{64}", digest)
        and str(receipt.get("id")) == env["ARTIFACT_ID"]
        and receipt.get("digest") == f"sha256:{digest}"
        and receipt.get("name") == name
        and receipt.get("expired") is False
        and str(run.get("id")) == env["GITHUB_RUN_ID"]
        and run.get("head_sha") == env["GITHUB_SHA"]
        and run.get("head_branch") == "main"
        and str(run.get("repository_id")) == env["GITHUB_REPOSITORY_ID"]
        and str(run.get("head_repository_id")) == env["GITHUB_REPOSITORY_ID"]
    ):
        raise ValueError("Artifact does not match the successful main-branch build")


def select_members(archive):
    recorded = {}
    for item in archive.infolist():
        if item.filename not in REQUIRED | OPTIONAL:
            continue
        if item.is_dir() or item.file_size <= 0 or item.filename in recorded:
            raise ValueError(f"Invalid or duplicated release member: {item.filename}")
        recorded[item.filename] = item
    if missing := REQUIRED - recorded.keys():
        raise ValueError(f"Missing release members: {sorted(missing)}")
    return recorded.values()


def verify_archive(source, digest, target):
    with source.open("rb") as stream:
        actual = hashlib.file_digest(stream, "sha256").hexdigest()
        if not hmac.compare_digest(digest, actual):
            raise ValueError("Downloaded archive digest differs from build receipt")
        stream.seek(0)
        with zipfile.ZipFile(stream) as archive:
            members = select_members(archive)
            target.mkdir()
            for item in members:
                with archive.open(item) as reader, (target / Path(item.filename).name).open("xb") as writer:
                    shutil.copyfileobj(reader, writer)


if __name__ == "__main__":
    if sys.argv[1] == "metadata":
        verify_metadata(json.loads(Path(sys.argv[2]).read_text()), os.environ)
    elif sys.argv[1] == "archive":
        verify_archive(Path(sys.argv[2]), os.environ["ARTIFACT_DIGEST"], Path(sys.argv[3]))
    else:
        raise SystemExit("Expected metadata or archive")
