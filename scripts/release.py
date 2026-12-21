#!/usr/bin/env python3
"""Build or check the five Argus Linux distribution files. Never publishes."""

import argparse
from datetime import UTC, datetime
import gzip
import hashlib
from io import BytesIO
import json
import os
from pathlib import Path
import platform
import re
import stat
import subprocess
import sys
import tarfile
import tempfile
import zlib

sys.dont_write_bytecode = True
import release_spdx

ROOT = Path(__file__).resolve().parents[1]
VERSION = "0.1.0"
TOOLCHAIN = "go1.26.10"
REPO = "Animus-OSC/argus-connection"
SAMPLE = "examples/audit-finalizer/"
PIN = "sha256:76028d172f4a5e95c17f4c8485bf6dab4b74a179055af72d11907917fa86a053"
GO_LICENSE = "911f8f5782931320f5b8d1160a76365b83aea6447ee6c04fa6d5591467db9dad"
SCHEMAS = tuple(f"schemas/{k}-v1.schema.json" for k in
                ("task", "plan", "outcome", "receipt", "audit-plan", "audit-results"))
FILES = ("LICENSE", "NOTICE", "docs/AUDIT-CONTRACT.md", "docs/VERIFY-RELEASE.md",
         "third_party/notices/nexus-proto-annotations-LICENSE.txt", *SCHEMAS,
         *(SAMPLE + f for f in ("README.md", "plan.json", "plan.sha256", "results-pass.json",
                                "results-incomplete.json", "evidence/e2e.txt", "evidence/ml.txt",
                                "evidence/security.txt", "evidence/unit.txt")))
MIB = 1024 * 1024
GO_ENV = dict(GOOS="linux", GOARCH="amd64", GOAMD64="v1", CGO_ENABLED="0", GOENV="off",
              GOWORK="off", GOPROXY="off", GOSUMDB="off", GOTOOLCHAIN="local", GOVCS="*:off")


def check(ok, why):
    if not ok:
        raise ValueError(why)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encode(obj):
    return (json.dumps(obj, indent=2, sort_keys=True, allow_nan=False) + "\n").encode()


def read(root, name, limit=MIB):
    # Build and output roots must be trusted and quiescent.
    path = root
    for part in Path(name).parts:
        path /= part
        check(not path.is_symlink() and not path.is_junction(), "link in input path")
    entry = path.stat()
    check(stat.S_ISREG(entry.st_mode) and entry.st_nlink == 1, "expected a single regular file")
    check(0 < entry.st_size <= limit, "invalid input size")
    with path.open("rb") as f:
        data = f.read(limit + 1)
    check(len(data) == entry.st_size, "input changed")
    return data


def git(*args):
    return subprocess.check_output(["git", "--no-replace-objects", "-c", "core.fsmonitor=false",
                                    *args], cwd=ROOT, timeout=60).decode().strip()


def checkout(commit):
    check(re.fullmatch(r"[0-9a-f]{40}", commit) and git("rev-parse", "HEAD") == commit,
          "expected exact checked-out commit")
    check(not git("status", "--porcelain", "--untracked-files=all", "--ignored=matching",
                  "--ignore-submodules=none"), "requires clean checkout, including ignored files")
    check(not git("rev-parse", "--show-prefix"), "build from repository root")
    return datetime.fromtimestamp(int(git("show", "-s", "--format=%ct", "HEAD")), UTC).strftime(
        "%Y-%m-%dT%H:%M:%SZ")


def public_modules(preview):
    modules = json.loads(read(ROOT, "modules.lock.json"))["modules"]
    selected = {}
    for path in ("modules/sdk", "examples/datalab-sdk"):
        row, = [m for m in modules if m["path"] == path]
        sha = row["sha"]
        check(row["visibility"] == "public" and re.fullmatch(r"[0-9a-f]{40}", sha),
              "invalid public pin")
        if not preview:
            check(git("ls-tree", "HEAD", path) == f"160000 commit {sha}\t{path}",
                  "gitlink differs from lock")
            if path == "modules/sdk":
                check(git("-C", path, "rev-parse", "HEAD") == sha, "SDK checkout unavailable")
                registry = json.loads(read(ROOT / path, "contracts.lock.json"))
                check(registry["sdk_version"] == "0.2.0" and
                      registry["sha256"] == {Path(n).name: digest(read(ROOT, n)) for n in SCHEMAS},
                      "SDK contract registry differs")
                for name in SCHEMAS:
                    check(read(ROOT / path / "python/src/argus_sdk", name) == read(ROOT, name), "SDK schema mismatch")
        selected[path] = sha
    return selected


def flags(version, commit):
    return ["-mod=vendor", "-trimpath", "-buildvcs=false",
            f"-ldflags=-buildid= -X main.version={version} -X main.commit={commit}"]


def compile_cli(go, work, commit, version, preview):
    check(go.is_absolute() and go.is_file(), "supply an absolute Go executable path")
    env = {k: os.environ[k] for k in ("SystemRoot", "WINDIR") if k in os.environ}
    env.update(GO_ENV, HOME=str(work), USERPROFILE=str(work), GOCACHE=str(work / "cache"),
               GOMODCACHE=str(work / "mod"), TMPDIR=str(work), TEMP=str(work), TMP=str(work),
               PATH=os.pathsep.join([str(go.parent), os.defpath]), GOMAXPROCS="2")

    def run(*args):
        return subprocess.check_output([go, *args], cwd=ROOT, env=env, timeout=300)

    toolchain = run("env", "GOVERSION").decode().strip()
    check(toolchain == TOOLCHAIN or (preview and toolchain == "go1.26.12"), "wrong Go version")
    if not preview:
        check(sys.platform == "linux" and platform.machine() == "x86_64", "native Linux required")
        run("list", "-mod=vendor", "-deps", "-test", "./...")
    target = work / "argus"
    run("build", *flags(version, commit), "-o", target, "./cmd/argus")
    meta = json.loads(run("version", "-m", "-json", target))
    module = read(ROOT, "go.mod").decode().splitlines()[0].split()[1]
    check(meta["GoVersion"] == toolchain and meta["Path"] == module + "/cmd/argus"
          and not meta.get("Deps"), "unexpected linked module or wrong main package")
    settings = {pair["Key"]: pair["Value"] for pair in meta["Settings"]}
    for k in ("GOOS", "GOARCH", "GOAMD64", "CGO_ENABLED"):
        check(settings[k] == GO_ENV[k], "wrong target")
    check(settings["-trimpath"] == "true", "build paths exposed")
    goroot = Path(run("env", "GOROOT").decode().strip())
    return read(work, "argus", 32 * MIB), read(goroot, "LICENSE"), toolchain


def archive(files):
    # No recursion or filesystem attributes. USTAR forbids implicit PAX records.
    buf = BytesIO()
    with gzip.GzipFile(filename="", fileobj=buf, mode="wb", mtime=0, compresslevel=9) as gz:
        with tarfile.open(mode="w", fileobj=gz, format=tarfile.USTAR_FORMAT) as tf:
            for name, data in sorted(files.items()):
                entry = tarfile.TarInfo(name)
                entry.size = len(data)
                entry.mode = 0o755 if name == "argus" else 0o644
                tf.addfile(entry, BytesIO(data))
    return buf.getvalue()


def unpack(data):
    # Inspect bounded canonical headers, never extract a supplied name or follow links.
    with gzip.GzipFile(fileobj=BytesIO(data)) as gz:
        raw = gz.read(48 * MIB)
    check(len(raw) < 48 * MIB, "archive exceeds limit")
    stream = BytesIO(raw)
    files = {}
    for name in sorted((*FILES, "argus", "GO-LICENSE", "README.md")):
        header = stream.read(512)
        entry = tarfile.TarInfo.frombuf(header, "utf-8", "strict")
        check(entry.name == name and entry.type == tarfile.REGTYPE and 0 < entry.size <= 32 * MIB,
              "unexpected or missing archive member")
        files[name] = stream.read(entry.size)
        stream.seek(-entry.size % 512, 1)
    check(archive(files) == data, "noncanonical archive or trailing data")
    return files


def sample(files):
    check("sha256:" + digest(files[SAMPLE + "plan.json"]) == PIN and
          files[SAMPLE + "plan.sha256"].decode().strip() == PIN, "wrong public plan")
    for case, count in (("pass", 4), ("incomplete", 3)):
        result = json.loads(files[SAMPLE + "results-" + case + ".json"])
        stages = result["stages"]
        check(result["plan_sha256"] == PIN and [s["stage_id"] for s in stages] ==
              ["unit", "security", "ml", "e2e"][:count], "wrong sample scope")
        for stage in stages:
            item, = stage["evidence"]
            path = stage["stage_id"] + ".txt"
            check(item["path"] == path and item["sha256"] ==
                  "sha256:" + digest(files[SAMPLE + "evidence/" + path]), "wrong fixture")


def smoke(files, work, commit):
    base = work / "unpacked example"
    for name, data in files.items():
        path = base / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    cli = base / "argus"
    cli.chmod(0o700)
    version = subprocess.check_output([cli, "--version"], cwd=base, env={}, timeout=10).decode()
    check(version == f"argus {VERSION} {commit} linux/amd64\n", "wrong CLI identity")
    root = base / SAMPLE
    for case, rc, state in (("pass", 0, "PASS"), ("incomplete", 2, "BLOCKED")):
        out = work / f"{case}.md"
        proc = subprocess.run([cli, "audit", "--plan", root / "plan.json", "--plan-sha256", PIN,
                               "--results", root / f"results-{case}.json", "--artifacts",
                               root / "evidence", "--out", out], capture_output=True,
                              cwd=base, timeout=10, env={})
        check(proc.returncode == rc and proc.stdout == f"AUDIT: {state}\n".encode()
              and not proc.stderr, "unexpected process result")
        report = out.read_text("utf-8")
        check(f"Result: **{state}**" in report.splitlines() and
              ("| e2e | NOT_RUN | NOT_RUN |" in report) == bool(rc), "wrong sample report")


def names(version):
    stem = f"argus_{version}_linux_amd64"
    return stem + ".tar.gz", stem + ".spdx.json", "BUILDINFO.json", "VERIFICATION.md"


def fileset(binary, license_text, version, commit):
    check(binary.startswith(b"\x7fELF\x02\x01") and binary[16:20] == b"\x02\x00\x3e\x00",
          "expected an x86-64 ELF executable")
    check(commit.encode() in binary and version.encode() in binary, "missing build identity")
    check(digest(license_text) == GO_LICENSE, "review Go license changes")
    files = {name: read(ROOT, name) for name in FILES}
    files["argus"] = binary
    files["GO-LICENSE"] = license_text
    files["README.md"] = (
        f"# Argus {version} for Linux x86-64\n\nSource commit \x60{commit}\x60.\n\n"
        "Start with [the two offline examples](docs/VERIFY-RELEASE.md). "
        "Use [the audit contract](docs/AUDIT-CONTRACT.md) for your own data.\n\n"
        "The examples are synthetic. Audit checks observation completeness and integrity. "
        "Review the observer, approval policy and release provenance independently.\n").encode()
    sample(files)
    return files


def bundle(archive_bytes, files, stamp, commit, toolchain, preview, run_id):
    version = VERSION + ("-dev" if preview else "")
    tar, sbom, info, notes = names(version)
    check(toolchain == TOOLCHAIN or (preview and toolchain == "go1.26.12"), "wrong toolchain")
    check(run_id is None or re.fullmatch("[1-9][0-9]{0,19}", run_id), "wrong run number")
    release_spdx.check_modules(read(ROOT, "vendor/modules.txt").decode())
    workflow = None
    if not preview:
        path = ".github/workflows/release.yml"
        workflow = dict(path=path, commit=commit, sha256=digest(read(ROOT, path)))
    manifest = dict(
        repository=REPO, commit=commit, source_time=stamp, version=version, preview=preview,
        go=toolchain, environment=GO_ENV, flags=flags(version, commit), workflow=workflow,
        packager=dict(python=platform.python_version(), zlib=zlib.ZLIB_RUNTIME_VERSION),
        build_id=f"{commit}-{toolchain}-linux-amd64-{version}", run_id=run_id,
        binary_sha256=digest(files["argus"]), archive_sha256=digest(archive_bytes),
        contracts=dict(version="v1", core=commit, pins=public_modules(preview),
                       sdk_version=None if preview else "0.2.0",
                       schemas={path: digest(files[path]) for path in SCHEMAS}),
    )
    status = ("Development snapshot. NO-GO. Commit may be local. SDK pins are declarations only. "
              "Native Linux archive scenarios NOT_RUN by the cross-build."
              if preview else
              "Native Linux x86-64 archive checks completed. PASS exited 0 and incomplete exited 2 "
              "with BLOCKED and E2E NOT_RUN. Separate qualification and attestations required.")
    link = f"https://github.com/{REPO}/actions/runs/{run_id}" if run_id else "Not a workflow run."
    header = (f"# Argus {version} verification\n\n{status}\n\n"
              f"Core \x60{commit}\x60, {toolchain}, linux/amd64.\n\n{link}\n\n")
    result = {tar: archive_bytes, sbom: encode(release_spdx.document(manifest)),
              info: encode(manifest), notes: header.encode() + files["docs/VERIFY-RELEASE.md"]}
    result["SHA256SUMS"] = "".join(f"{digest(v)}  {k}\n" for k, v in result.items()).encode()
    return result


def build(args, stamp):
    check(not args.out.exists() and not args.out.is_symlink(), "output directory must be new")
    check(not args.out.resolve().is_relative_to(ROOT), "use an output path outside the checkout")
    with tempfile.TemporaryDirectory(prefix="argus-dist-") as folder:
        work = Path(folder)
        binary, license_text, toolchain = compile_cli(args.go, work, args.commit, args.version,
                                                      args.preview)
        files = fileset(binary, license_text, args.version, args.commit)
        compressed = archive(files)
        contents = unpack(compressed)
        check(files == contents, "archive roundtrip failed")
        result = bundle(compressed, files, stamp, args.commit, toolchain, args.preview, args.run_id)
        if not args.preview:
            smoke(contents, work, args.commit)
    checkout(args.commit)
    args.out.mkdir(mode=0o700)
    # A partial export lacks the final checksum file or fails readback.
    for name, data in result.items():
        with (args.out / name).open("xb") as dest:
            dest.write(data)


def verify(out, commit, stamp, version, preview, expected_sums=None):
    tar, sbom, info, notes = names(version)
    allowed = {tar, sbom, info, notes, "SHA256SUMS"}
    check(not out.is_symlink() and not out.is_junction(), "output directory is a link")
    check({f.name for f in out.iterdir()} == allowed, "unexpected file inventory")
    actual = {name: read(out, name, 40 * MIB if name == tar else MIB) for name in allowed}
    checksum = digest(actual["SHA256SUMS"])
    if expected_sums is not None:
        check(checksum == expected_sums, "independent checksum mismatch")
    meta = json.loads(actual[info])
    files = unpack(actual[tar])
    check(files == fileset(files["argus"], files["GO-LICENSE"], version, commit),
          "archive differs from public sources")
    expected = bundle(actual[tar], files, stamp, commit, meta["go"], preview, meta["run_id"])
    check(actual == expected, "asset or metadata mismatch")
    return checksum


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("action", choices=["build", "verify"])
    parser.add_argument("--commit", required=True, help="full independent checkout SHA")
    parser.add_argument("--out", type=Path, required=True, help="five-file distribution directory")
    parser.add_argument("--go", type=Path, help="absolute Go executable for build")
    parser.add_argument("--preview", action="store_true", help="development snapshot, no release")
    parser.add_argument("--run-id", help="numeric GitHub Actions run ID for build")
    parser.add_argument("--expected-sums", help="independent SHA-256 of SHA256SUMS for verify")
    args = parser.parse_args()
    if sys.version_info[:2] != (3, 12):
        parser.error("Python 3.12 required for canonical archive regeneration")
    args.version = VERSION + ("-dev" if args.preview else "")
    try:
        stamp = checkout(args.commit)
        if args.action == "build":
            check(args.go and args.expected_sums is None, "build needs --go and no --expected-sums")
            build(args, stamp)
        else:
            check(not args.go and args.run_id is None, "verify does not take --go or --run-id")
            check(args.preview or args.expected_sums, "provide the authenticated --expected-sums")
        sha = verify(args.out, args.commit, stamp, args.version, args.preview, args.expected_sums)
    except (OSError, ValueError, EOFError, TypeError, RecursionError, KeyError, AttributeError,
            tarfile.TarError, zlib.error, subprocess.SubprocessError) as exc:
        print(f"BLOCKED: {exc}", file=sys.stderr)
        return 2
    print(f"Inventory and byte consistency verified for {args.version}. SHA256SUMS {sha}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
