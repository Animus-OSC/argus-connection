"""Offline packaging invariants. Test ELF bytes are inert, never executed."""
from io import BytesIO, StringIO
import gzip
import json
import os
import subprocess
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest.mock import patch

import qualify
import release as dist
import release_spdx


SHA = "a" * 40
STAMP = "2026-01-01T00:00:00Z"
VERSION = "0.1.0-dev"
BINARY = b"\x7fELF\x02\x01" + bytes(10) + b"\2\0\x3e\0" + (VERSION + SHA).encode()
LICENSE = b"synthetic Go notice\n"


class DistributionTests(unittest.TestCase):
    def setUp(self):
        p = patch.object(dist, "GO_LICENSE", dist.digest(LICENSE))
        p.start()
        self.addCleanup(p.stop)
        self.files = dist.fileset(BINARY, LICENSE, VERSION, SHA)
        self.data = dist.archive(self.files)
        self.assets = dist.bundle(self.data, self.files, STAMP, SHA, "go1.26.12", True, None)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name)
        for name, value in self.assets.items():
            (self.out / name).write_bytes(value)

    def verify(self, expected=None):
        return dist.verify(self.out, SHA, STAMP, VERSION, True, expected)

    def test_canonical_order_and_headers(self):
        self.assertEqual(dist.archive(dict(reversed(self.files.items()))), self.data)
        self.assertEqual(self.files, dist.unpack(self.data))
        with tarfile.open(fileobj=BytesIO(self.data), mode="r:gz") as tf:
            self.assertEqual(tf.getnames(), sorted(self.files))
            self.assertEqual(6, len([p for p in tf.getnames() if p.startswith("schemas/")]))
            for m in tf:
                self.assertTrue(m.isreg())
                self.assertEqual((0, 0, 0, "", ""), (m.mtime, m.uid, m.gid, m.uname, m.gname))
                self.assertEqual(m.mode, 0o755 if m.name == "argus" else 0o644)

    def test_external_digest(self):
        expected = dist.digest(self.assets["SHA256SUMS"])
        self.assertEqual(expected, self.verify(expected))
        with self.assertRaises(ValueError):
            self.verify("1" * 64)

    def test_explicit_inventory(self):
        self.assertEqual(len(self.assets), 5)
        self.assertEqual(len(self.assets["SHA256SUMS"].splitlines()), 4)
        (self.out / "unexpected").touch()
        with self.assertRaises(ValueError):
            self.verify()

    def test_spdx_links_and_scope(self):
        doc = json.loads(self.assets[dist.names(VERSION)[1]])
        self.assertEqual(doc["spdxVersion"], "SPDX-2.3")
        packages = doc["packages"]
        ids = {p["SPDXID"] for p in packages}
        self.assertEqual(len(ids), len(packages))
        self.assertEqual(len(ids), 3 + len(release_spdx.MODULES))
        self.assertEqual(packages[0]["checksums"][0]["checksumValue"], dist.digest(BINARY))
        self.assertEqual({rel["relatedSpdxElement"] for rel in doc["relationships"]}, ids)
        self.assertEqual([r["relatedSpdxElement"] for r in doc["relationships"]
                          if r["relationshipType"] == "STATIC_LINK"], ["SPDXRef-Go"])

    def test_inventory_pin(self):
        text = (dist.ROOT / "vendor/modules.txt").read_text("utf-8")
        for bad in (text.replace("v1.1.1", "v9.9.9"), "", text + "# unknown v1.0\n"):
            with self.assertRaises(ValueError):
                release_spdx.check_modules(bad)

    def test_metadata_rewrite_with_new_checksums(self):
        for name in ("BUILDINFO.json", "VERIFICATION.md", dist.names(VERSION)[1]):
            with self.subTest(name=name):
                new = self.assets[name] + b"\n"
                (self.out / name).write_bytes(new)
                sums = self.assets["SHA256SUMS"].replace(dist.digest(self.assets[name]).encode(),
                                                        dist.digest(new).encode())
                (self.out / "SHA256SUMS").write_bytes(sums)
                with self.assertRaises(ValueError):
                    self.verify()
                (self.out / name).write_bytes(self.assets[name])

    def test_archive_addition_and_truncation(self):
        for data in (self.data[:-3], self.data + b"\x00",
                     dist.archive({**self.files, "../outside": b"x"}),
                     dist.archive({**self.files, "/absolute": b"x"}),
                     dist.archive({**self.files, "private/report.log": b"x"})):
            with self.assertRaises((ValueError, EOFError, OSError, tarfile.TarError)):
                dist.unpack(data)

    def test_links_duplicates_and_mode(self):
        raw = gzip.decompress(self.data)
        first = tarfile.TarInfo.frombuf(raw[:512], "utf8", "strict")
        size = 512 + (first.size + 511) // 512 * 512
        with self.assertRaises(ValueError):
            dist.unpack(gzip.compress(raw[:size] + raw, mtime=0))
        for kind in (tarfile.SYMTYPE, tarfile.LNKTYPE, tarfile.REGTYPE):
            first.type = kind
            first.mode = 0o777
            with self.assertRaises(ValueError):
                dist.unpack(gzip.compress(first.tobuf() + raw[512:], mtime=0))

    def test_changed_example(self):
        self.files[dist.SAMPLE + "evidence/ml.txt"] += b"x"
        with self.assertRaises(ValueError):
            dist.sample(self.files)

        # Qualification runs both positive and deliberately blocked examples.
        # A signal or a lost verdict must survive the wrapper as UNCERTAIN.
        def run_example(expected):
            return qualify.invoke("argus", self.out, expected, "demo")

        for expected, actual, result in ((0, 0, 0), (2, 2, 0), (0, 1, 1), (0, 2, 2),
                                         (2, 0, 2), (0, 4, 4), (2, -9, 4), (0, 137, 4),
                                         (0, subprocess.TimeoutExpired("argus", 75), 4)):
            with (
                self.subTest(expected=expected, actual=actual),
                patch("sys.stderr", new=StringIO()) as stderr,
                patch.object(qualify.subprocess, "run") as child,
                patch.object(qualify, "run", run_example),
            ):
                if isinstance(actual, Exception):
                    child.side_effect = actual
                else:
                    child.return_value.returncode = actual
                self.assertEqual(qualify.main(expected), result)
                self.assertEqual("UNCERTAIN" in stderr.getvalue(), result == 4)
                child.assert_called_once()

    def test_no_dev_promotion(self):
        with self.assertRaises(ValueError):
            dist.bundle(self.data, self.files, STAMP, SHA, "go1.26.10", False, None)

    def test_file_limits(self):
        with self.assertRaises(ValueError):
            dist.read(self.out, "BUILDINFO.json", 1)
        if os.name == "posix":
            (self.out / "alias").symlink_to("BUILDINFO.json")
            with self.assertRaises(ValueError):
                dist.read(self.out, "alias")


if __name__ == "__main__":
    unittest.main()
