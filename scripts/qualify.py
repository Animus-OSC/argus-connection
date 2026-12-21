#!/usr/bin/env python3
"""Run the trusted, previously approved Linux binary against the two fixed execution profiles."""
import argparse
from functools import partial
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
from uuid import uuid4

BASE = Path(__file__).resolve().parents[1]
SDK = "836c8dabf1899aec173ad2c240dfaa8b4968a297"
TREE = "sha256:2d47f977d4aabdd1f5544ef53b3fabab01584ab23fced97db6c87b7a9fdbaa83"


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def digest(path):
    return "sha256:" + sha256(path.read_bytes()).hexdigest()


def unique(pairs):
    check(len(pairs) == len(dict(pairs)), "duplicate JSON key")
    return dict(pairs)


class FailedCheck(Exception):
    pass


class UncertainOutcome(Exception):
    pass


def invoke(binary, path, expected, *opts):
    proc = subprocess.run([binary, *opts], stdin=subprocess.DEVNULL, capture_output=True,
                          timeout=75, env={"PATH": "/usr/bin:/bin", "LANG": "C"}, cwd=path)
    if proc.returncode == expected:
        return proc.stdout
    reason = f"{opts[0]} returned {proc.returncode}, expected {expected}"
    if proc.returncode == 1:
        raise FailedCheck(reason)
    if proc.returncode in (0, 2):
        raise ValueError(reason)
    # Exit 4, a signal or an undocumented exit leaves completion unknown.
    raise UncertainOutcome(reason)


def run(args):
    check(sys.platform == "linux" and platform.machine() == "x86_64" and os.geteuid() != 0,
          "non-root Linux x86-64 required")
    check([x.split(":")[0].strip() for x in Path("/proc/net/dev").read_text().splitlines()[2:]] == ["lo"], "use a dedicated offline network namespace")
    check(args.binary.is_absolute() and args.binary.is_file() and not args.binary.is_symlink()
          and digest(args.binary) == args.digest, "binary approval mismatch")
    check(args.repo.is_absolute() and (args.repo / ".git").is_dir(), "standalone SDK clone required")
    check(args.out.is_absolute() and args.out.resolve() == args.out
          and not args.out.is_relative_to(args.repo.resolve()), "invalid evidence path")
    check(re.fullmatch("[0-9a-f]{40}", args.commit), "full approved core SHA required")
    check(subprocess.check_output(["/usr/bin/git", "rev-parse", "HEAD"], cwd=BASE,
                                  timeout=10, env={}).decode().strip() == args.commit, "wrong checkout")
    args.out.mkdir(mode=0o700)
    path = args.out

    cli = partial(invoke, args.binary, path)
    version = cli(0, "--version").decode().strip()
    check(version == f"argus 0.1.0 {args.commit} linux/amd64", "wrong CLI version")
    receipt = path / "receipt.json"
    opts = ("demo", "--state-dir", path / "ledger", "--out")
    outcome = json.loads(cli(0, *opts, receipt), object_pairs_hook=unique)
    check(outcome["state"] == "PASS" and outcome["evidence"]["receipt"]["observation"]["tests_run"] == 2
          and receipt.stat().st_mode & 0o777 == 0o600, "demo incomplete")
    verified = cli(0, "verify", "--receipt", receipt, "--sha256", outcome["evidence"]["sha256"])
    check(verified.startswith(b"VERIFIED"), "verification absent")
    cli(2, *opts, path / "repeated.json")
    check(not (path / "repeated.json").exists(), "duplicate produced evidence")
    run_id = str(uuid4())
    options = ("run-profile", "--profile", "datalab-sdk-unit/v1", "--repo", args.repo,
               "--run-id", run_id, "--source-sha")
    cli(2, *options, "a" * 40, "--out-dir", path / "wrong")
    check(not (path / "wrong").exists(), "unapproved attempt started")
    output = path / "profile"
    check(cli(0, *options, SDK, "--out-dir", output) == b"PROFILE: PASS\n", "profile verdict")

    def load(name):
        return json.loads((output / name).read_bytes(), object_pairs_hook=unique)

    check(output.stat().st_mode & 0o777 == 0o700, "profile directory permissions")
    check(all(f.is_file() and not f.is_symlink() and f.stat().st_mode & 0o777 == 0o600
              for f in output.iterdir()), "nonprivate profile artifacts")
    src = load("source.json")
    check(src["bytes"] == 116817 and src["files"] == 22 and src["source_sha"] == SDK
          and src["observed_tree_sha256"] == TREE and src["state"] == "PASS", "unqualified source")
    catalog = (BASE / "internal/profile/catalog_ids.go").read_text()
    ids = sorted(re.findall(r'^\s*"(tests\.[\w.]+)",', catalog, re.M))
    observed = load("unit-result.json")
    check(len(set(ids)) == len(ids) == 33 and observed["completed"] is True
          and sorted(observed["discovered_ids"]) == ids
          and sorted(record["id"] for record in observed["records"]) == ids
          and all(record["status"] == "PASS" for record in observed["records"]), "test identity mismatch")
    check(load("execution.json")["exit_code"] == 0 and load("attempt.json")["run_id"] == run_id,
          "execution identity")
    plan = output / "plan.json"
    approved = digest(plan)
    check((output / "plan.sha256").read_text().strip() == approved
          and load("attempt.json")["plan_sha256"] == approved, "attempt to plan binding")
    check(load("plan.json")["stages"] == [{"id": "source-snapshot", "kind": "static"},
                                           {"id": "sdk-unit", "kind": "unit"}], "profile scope")
    cli(0, "audit", "--plan", plan, "--plan-sha256", approved, "--results", output / "results.json",
        "--artifacts", output, "--out", path / "replayed.md")
    complete = load("complete.json")
    check(complete["state"] == "PASS" and complete["audit_sha256"] == digest(output / "audit.md")
          == digest(path / "replayed.md") and digest(args.binary) == args.digest, "completion mismatch")
    print(json.dumps(dict(version=version, binary=args.digest, profile=SDK, ids=ids, scope="demo and SDK unit",
                          status="PASS", audit=complete["audit_sha256"])))


def main(args):
    try:
        run(args)
    except FailedCheck as error:
        print("FAIL:", error, file=sys.stderr)
        return 1
    except (UncertainOutcome, subprocess.TimeoutExpired) as error:
        reason = str(error) if isinstance(error, UncertainOutcome) else "operation timed out"
        print(f"UNCERTAIN: {reason}. Reconcile the operation before retrying.", file=sys.stderr)
        return 4
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
        print("Qualification blocked:", error, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    for name in ("binary", "out", "repo"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--digest", required=True)
    parser.add_argument("--commit", required=True)
    sys.exit(main(parser.parse_args()))
