#!/usr/bin/env python3
"""Black-box checks against one compiled CLI. No repository programs are run."""
import argparse
import copy
import hashlib
import json
import os
import sys
from pathlib import Path
import runpy
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PLAN = "sha256:76028d172f4a5e95c17f4c8485bf6dab4b74a179055af72d11907917fa86a053"
MARKER = "PRIVATE_BODY_123456"
STATES = {0: "PASS", 1: "FAIL", 2: "BLOCKED", 4: "UNCERTAIN"}


def require(ok, label):
    if not ok:
        raise ValueError(label)


def digest(raw):
    return "sha256:" + hashlib.sha256(raw).hexdigest()


def exercise(binary, root):
    calls = 0

    def run(code, *opts):
        nonlocal calls
        calls += 1
        proc = subprocess.run([binary, *opts], cwd=root, timeout=15, capture_output=True,
                              stdin=subprocess.DEVNULL, check=False)
        require(proc.returncode == code, f"call {calls} {opts[0]} expected {code}, got {proc.returncode}")
        require(MARKER.encode() not in proc.stdout + proc.stderr, "diagnostic leak")
        if code == 0:
            require(not proc.stderr, "unexpected error text")
        return proc.stdout.decode("utf-8")

    for name in ((), ("audit",), ("verify",), ("demo",), ("run-profile",)):
        usage = run(0, *name, "--help")
        require(all(x in usage for x in ("Usage:", "Example:", "Exit codes:")), "help")
    version = run(0, "--version").strip()
    require(len(version.split()) == 4 and version.startswith("argus "), "version")
    for opts in (("bad",), ("--version", "extra"), ("demo",), ("run-profile",),
                 ("verify",), ("audit",), ("audit", "--" + MARKER, "bad")):
        require(not run(2, *opts), "invalid invocation emitted a result")
    require(not list(root.iterdir()), "metadata or invalid invocation wrote files")
    fixture = root / "fixture with spaces"
    shutil.copytree(ROOT / "examples/audit-finalizer", fixture)
    plan, evidence = fixture / "plan.json", fixture / "evidence"
    require(digest(plan.read_bytes()) == PLAN, "published plan drift")
    original = json.loads((fixture / "results-pass.json").read_bytes())
    refs = {path: path.read_bytes() for path in fixture.rglob("*") if path.is_file()}

    def audit(case, code, data, *texts, rejected=False, expected=PLAN, artifacts=evidence):
        source = root / f"{case}.json"
        if isinstance(data, Path):
            source = data
        else:
            source.write_bytes(data if isinstance(data, bytes) else json.dumps(data).encode())
        report = root / f"{case}.md"
        args = ["audit", "--plan", plan, "--plan-sha256", expected,
                "--results", source, "--artifacts", artifacts, "--out", report]
        out = run(code, *args)
        if rejected:
            require(not report.exists() and not out, case)
            return
        require(out == f"AUDIT: {STATES[code]}\n", case + " status")
        raw = report.read_bytes()
        body = raw.decode()
        require(MARKER not in body, case + " leaked artifact")
        if os.name == "posix":
            require(report.stat().st_mode & 0o777 == 0o600, "report permissions")
        for want in (f"Result: **{STATES[code]}**", PLAN, digest(source.read_bytes()), "Next:", *texts):
            require(want in body, case + " missing " + want)
        require(not run(2, *args), "overwrite returned a result")
        require(report.read_bytes() == raw, "old file changed")
        require(not run(2, *args[:-1], root / "duplicate.md", "--plan", plan), "duplicate")
        require(not (root / "duplicate.md").exists(), "duplicate flag accepted")

    audit("complete", 0, fixture / "results-pass.json", "| e2e | PASS | PASS |")
    audit("absent", 2, fixture / "results-incomplete.json", "| e2e | NOT_RUN | NOT_RUN |")
    audit("empty", 2, dict(original, stages=[]), "NOT_RUN", "NOT_CHECKED")
    audit("scope", 2, dict(original, run_id="other"), rejected=True)
    audit("root", 2, original, artifacts=root / "unavailable", rejected=True)
    audit("pin", 2, original, expected="sha256:" + "0"*64, rejected=True)
    audit("duplicate", 2, b'{"version":"other",' + json.dumps(original).encode()[1:], rejected=True)
    audit("encoding", 2, b'{"version":"\xff"}', rejected=True)
    audit("tail", 2, json.dumps(original).encode() + b"{}", rejected=True)
    audit("reverse", 0, dict(original, stages=original["stages"][::-1]))
    bad = copy.deepcopy(original)
    bad["stages"][0].update(state="FAIL", exit_code=1)
    audit("failure", 1, bad, "FAIL | FAIL")
    bad["stages"].pop()
    audit("mixed", 2, bad, "FAIL | FAIL", "NOT_RUN | NOT_RUN")
    bad["stages"][1].update(state="UNCERTAIN", exit_code=None)
    audit("lost", 4, bad, "UNCERTAIN | UNCERTAIN", "FAIL | FAIL", "NOT_RUN | NOT_RUN", "reconcile")
    other = root / "changed"
    shutil.copytree(evidence, other)
    (other / "unit.txt").write_text(MARKER)
    audit("tampered", 2, original, "unit.txt", "PASS | BLOCKED", "digest mismatch", artifacts=other)
    require(all(p.read_bytes() == b for p, b in refs.items()), "fixture changed")

    # A tiny independent collector illustrates the distinction between
    # discovery/completion, test count, findings and a known metric miss.
    for kind, count, value, lost, expected in [
        ("security", 100, 0, False, 0), ("security", 0, 0, False, 2),
        ("security", 100, 1, False, 1), ("ml", 100, 95, False, 0),
        ("ml", 100, 94, False, 1), ("ml", 95, 95, False, 2), ("ml", 0, 0, True, 4),
    ]:
        case = f"{kind}-{count}-{value}-{expected}"
        doc = copy.deepcopy(original)
        item = next(s for s in doc["stages"] if s["stage_id"] == kind)
        metric = "accuracy >= 0.95" if kind == "ml" else "findings == 0"
        passed = value * 100 >= 95 * count if kind == "ml" else value == 0
        rc = 4 if lost else 2 if count != 100 else 0 if passed else 1
        sample = {"target": "synthetic-v1", "evaluator": "fixture-v1", "expected": 100,
                  "observed": count, "metric": metric, "value": value, "lost": lost,
                  "sample": "synthetic-holdout-v1", "private_marker": MARKER}
        b = json.dumps(sample, sort_keys=True).encode()
        (other / "unit.txt").write_bytes((evidence / "unit.txt").read_bytes())
        (other / "measurement.json").write_bytes(b)
        item.update(state=STATES[rc], exit_code=rc if rc < 2 else None, checks_run=count,
                    summary=f"{metric}, observed {value} across {count} objects",
                    evidence=[{"path": "measurement.json", "sha256": digest(b)}])
        audit(case, expected, doc, metric, artifacts=other)

    if sys.platform == "linux":
        # A type check after open would hang on this named pipe.
        os.mkfifo(root / "pipe", mode=0o600)
        require(not run(2, "verify", "--receipt", "pipe", "--sha256", PLAN), "FIFO accepted")
        os.symlink(fixture / "results-pass.json", root / "alias")
        audit("symlink-input", 2, root / "alias", rejected=True)
    gate = runpy.run_path(str(ROOT / "scripts/verify-receipt-schema.py"))
    corpus = json.loads((ROOT / "pkg/evidence/testdata/receipt-wire-v1.json").read_bytes())
    gate["validate_corpus"](json.loads((ROOT / "schemas/receipt-v1.schema.json").read_bytes()), corpus)
    require(len(corpus["cases"]) >= 88, "receipt corpus truncated")
    for case in corpus["cases"]:
        value = gate["materialize"](corpus, case)
        (root / "envelope.json").write_bytes(json.dumps(value).encode())
        expected = corpus["bases"][case["base"]]["sha256"]
        out = run(0 if case["verify_valid"] else 2, "verify", "--receipt", "envelope.json",
                  "--sha256", expected)
        require(out.startswith("VERIFIED") == case["verify_valid"], case["name"])
    return {"version": version, "binary": digest(binary.read_bytes()), "calls": calls,
            "receipt_cases": len(corpus["cases"]), "synthetic_domain_cases": 7, "status": "PASS"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    with tempfile.TemporaryDirectory(prefix="argus cli ") as tmp:
        print(json.dumps(exercise(parser.parse_args().binary.resolve(strict=True), Path(tmp).resolve())))
