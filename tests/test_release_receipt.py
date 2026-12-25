import hashlib
import io
import json
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest
import warnings
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from presentation import assemble

REQUIRED = ["workspaces/workspace-tour.mp4", "workspaces/verification.json",
            "gallery-verification.json", "gallery-verified.png"]
REELS = ["presentation-package/combined-reel.mp4", "presentation-package/combined-reel.webm"]


def presentation(mode):
    files = {
        "index.html": b"live demo" if mode == "label" else b"FICTIONAL DEMO x",
        "evidence-index.json": json.dumps({
            "fixtureOnly": mode != "scope", "upstreamExecuted": mode == "upstream",
        }).encode(),
        "path/asset.json": b'{"synthetic":true}',
    }
    checksums = {k: hashlib.sha256(v).hexdigest() for k, v in files.items()}
    if mode == "wrong-hash":
        checksums["index.html"] = "a" * 64
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as bundle:
        for key, value in files.items():
            bundle.writestr(key, value)
        if mode == "unlisted":
            bundle.writestr("unexpected.txt", b"not authorized")
        if mode == "traversal":
            bundle.writestr("../unexpected.txt", b"not authorized")
        bundle.writestr("checksums.json", json.dumps(checksums))
    return stream.getvalue()


class ReleaseReceiptTests(unittest.TestCase):
    def check_archive(self, mode, error=None, reels=()):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            if mode == "assembled":
                (root / "docs").mkdir()
                (root / "docs/SOURCES.md").write_text("# Synthetic references")
                package = Path(assemble(root, media_tools=False)["archive"]).read_bytes()
            else:
                package = presentation(mode)
            files = {name: b"synthetic fixture" for name in [*REQUIRED, *reels]}
            files["presentation.zip"] = package
            outer = root / "outer.zip"
            with zipfile.ZipFile(outer, "w") as archive:
                for name, data in files.items():
                    if name == REQUIRED[0]:
                        if mode == "missing":
                            continue
                        if mode == "empty":
                            data = b""
                        if mode == "symlink":
                            name = zipfile.ZipInfo(name)
                            name.external_attr = (stat.S_IFLNK | 0o777) << 16
                    archive.writestr(name, data)
                if mode == "duplicate":
                    with warnings.catch_warnings():
                        warnings.filterwarnings("ignore", "Duplicate name")
                        archive.writestr(REQUIRED[0], b"second copy")
                archive.writestr("nonpublishable.txt", b"negative control")
            digest = hashlib.sha256(outer.read_bytes()).hexdigest()
            target, receipt = root / "stage", root / "assets.json"
            result = subprocess.run(
                [sys.executable, str(ROOT / "tools/release_receipt.py"), "archive",
                 str(outer), str(target), str(receipt)],
                env={"ARTIFACT_DIGEST": "0" * 64 if mode == "wrong-archive" else digest},
                capture_output=True, text=True,
            )
            if error:
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(error, result.stderr)
                self.assertFalse(receipt.exists())
                if mode == "wrong-archive":
                    self.assertFalse(target.exists())
                return
            self.assertEqual(result.returncode, 0, result.stderr)
            expected = {Path(name).name: "sha256:" + hashlib.sha256(data).hexdigest()
                        for name, data in files.items()}
            self.assertEqual(json.loads(receipt.read_text()), expected)
            self.assertEqual({p.name for p in target.iterdir()}, set(expected))
            self.assertEqual(len(result.stdout.splitlines()), len(expected) + 1)
            for name, data in files.items():
                self.assertEqual((target / Path(name).name).read_bytes(), data)

    def test_allowlist_and_assembler_compatibility(self):
        self.check_archive("good")
        self.check_archive("assembled", reels=REELS)
        for reel in REELS:
            with self.subTest(reel=reel):
                self.check_archive("good", reels=[reel])

    def test_invalid_archive_never_produces_upload_receipt(self):
        for mode, error in {
            "wrong-archive": "Downloaded archive digest differs",
            "missing": "Missing release members",
            "duplicate": "duplicated release member",
            "empty": "Invalid or duplicated release member",
            "symlink": "Invalid or duplicated release member",
            "wrong-hash": "differs from its manifest",
            "unlisted": "does not match its checksum manifest",
            "traversal": "unsafe or duplicate member",
            "scope": "missing fixture-only scope",
            "upstream": "missing fixture-only scope",
            "label": "missing its visible audience label",
        }.items():
            with self.subTest(mode=mode):
                self.check_archive(mode, error)


if __name__ == "__main__":
    unittest.main()
