"""Fail-closed validation of the immutable Strix-to-release handoff."""
import hashlib
import hmac
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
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


def sha256_stream(stream):
    digest = hashlib.sha256()
    for chunk in iter(lambda: stream.read(1024 * 1024), b""):
        digest.update(chunk)
    return digest.hexdigest()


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
        if (item.is_dir() or stat.S_ISLNK(item.external_attr >> 16)
                or item.file_size <= 0 or item.filename in recorded):
            raise ValueError(f"Invalid or duplicated release member: {item.filename}")
        recorded[item.filename] = item
    if missing := REQUIRED - recorded.keys():
        raise ValueError(f"Missing release members: {sorted(missing)}")
    return recorded.values()


def verify_archive(source, digest, target):
    with source.open("rb") as stream:
        actual = sha256_stream(stream)
        if not hmac.compare_digest(digest, actual):
            raise ValueError("Downloaded archive digest differs from build receipt")
        stream.seek(0)
        with zipfile.ZipFile(stream) as archive:
            members = select_members(archive)
            target.mkdir()
            for item in members:
                with archive.open(item) as reader, (target / Path(item.filename).name).open("xb") as writer:
                    shutil.copyfileobj(reader, writer)


def verify_presentation(path):
    """Verify the manifest's exact file set, checksums, and stated fixture scope."""
    with zipfile.ZipFile(path) as bundle:
        names = set()
        for item in bundle.infolist():
            name = item.filename
            parsed = PurePosixPath(name)
            if (
                item.is_dir() or stat.S_ISLNK(item.external_attr >> 16)
                or parsed.is_absolute() or ".." in parsed.parts
                or "\\" in name or parsed.as_posix() != name or name in names
            ):
                raise ValueError("Presentation ZIP contains an unsafe or duplicate member")
            names.add(name)
        if not {"checksums.json", "evidence-index.json", "index.html"} <= names:
            raise ValueError("Presentation ZIP is missing its verification files")
        checksums = json.loads(bundle.read("checksums.json"), object_pairs_hook=unique_object)
        if not isinstance(checksums, dict) or set(checksums) != names - {"checksums.json"}:
            raise ValueError("Presentation ZIP does not match its checksum manifest")
        for name, expected in checksums.items():
            if not isinstance(expected, str) or not re.fullmatch(r"[0-9a-f]{64}", expected):
                raise ValueError("Invalid presentation member digest")
            with bundle.open(name) as member:
                actual = sha256_stream(member)
            if not hmac.compare_digest(actual, expected):
                raise ValueError("Presentation member digest differs from its manifest")
        evidence = json.loads(bundle.read("evidence-index.json"), object_pairs_hook=unique_object)
        if evidence.get("fixtureOnly") is not True or evidence.get("upstreamExecuted") is not False:
            raise ValueError("Presentation is missing fixture-only scope")
        if b"FICTIONAL DEMO " not in bundle.read("index.html"):
            raise ValueError("Presentation is missing its visible audience label")
        return len(checksums)


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate presentation manifest key")
        result[key] = value
    return result


if __name__ == "__main__":
    if sys.argv[1] == "metadata":
        verify_metadata(json.loads(Path(sys.argv[2]).read_text(), object_pairs_hook=unique_object), os.environ)
    elif sys.argv[1] == "archive":
        target = Path(sys.argv[3])
        verify_archive(Path(sys.argv[2]), os.environ["ARTIFACT_DIGEST"], target)
        count = verify_presentation(target / "presentation.zip")
        print(f"Verified {count} presentation member digests")
        digests = {}
        for asset in sorted(target.iterdir()):
            with asset.open("rb") as stream:
                digest = sha256_stream(stream)
            print(f"{digest}  {asset.name}")
            digests[asset.name] = f"sha256:{digest}"
        if len(sys.argv) == 5:
            # Keep the upload receipt outside the directory of release assets.
            with Path(sys.argv[4]).open("x") as receipt:
                json.dump(digests, receipt)
    else:
        raise SystemExit("Expected metadata or archive")
