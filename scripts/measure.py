#!/usr/bin/env python3
"""Measure one trusted CLI. Linux qualification needs strace and a private network namespace."""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
from math import ceil
import os
from pathlib import Path
import platform
import subprocess
import sys
import signal
import tempfile
import time

MIB = 1 << 20
MARKER = b"PRIVATE-EVIDENCE-CANARY-b8810c"
TARGET = 30


def digest(data):
    return "sha256:" + sha256(data).hexdigest()


def require(value, reason):
    if not value:
        raise ValueError(reason)


def inputs(root):
    data = root / "evidence"
    data.mkdir()
    plan = dict(version="argus.audit-plan/v1", run_id="perf-01", project_id="synthetic",
                source=dict(repository="local-fixture", sha="1" * 40), stages=[])
    rows = []
    for n in range(10):
        name = f"sample-{n:02d}"
        blob = (MARKER + bytes([n]) * MIB)[:MIB]
        (data / name).write_bytes(blob)
        plan["stages"].append(dict(id=name, kind="custom"))
        rows.append(dict(stage_id=name, state="PASS", checks_run=1, exit_code=0,
                         summary="Synthetic size probe", evidence=[dict(path=name, sha256=digest(blob))]))
    approval = json.dumps(plan).encode()
    results = json.dumps(dict(version="argus.audit-results/v1", run_id=plan["run_id"],
                              project_id=plan["project_id"], source_sha=plan["source"]["sha"],
                              plan_sha256=digest(approval), stages=rows)).encode()
    (root / "plan").write_bytes(approval)
    (root / "results").write_bytes(results)
    return ["audit", "--plan", root / "plan", "--plan-sha256", digest(approval),
            "--results", root / "results", "--artifacts", data]


def timeout(signum, frame):
    raise TimeoutError("audit exceeded 15 seconds")


def measure(binary, root, diagnostic, tracer=Path('/usr/bin/strace')):
    linux = sys.platform == "linux" and platform.machine() == "x86_64"
    if linux:
        signal.signal(signal.SIGALRM, timeout)
    if not diagnostic:
        require(linux and os.geteuid() != 0, "use non-root Linux x86-64")
        require([x.split(":")[0].strip() for x in Path("/proc/net/dev").read_text().splitlines()[2:]] == ["lo"], "run in a dedicated offline network namespace")
        require(tracer.is_absolute() and tracer.is_file(), "provide an absolute path to trusted strace")
        tracing = [tracer, "-f", "-qq", "-e", "trace=network", "-e", "signal=none", "-o"]
        control = root / "control.trace"
        test = subprocess.run([*tracing, control, sys.executable, "-I", "-S", "-c",
                               "import socket; socket.socket().close()"],
                              capture_output=True, timeout=10, check=False, env={})
        require(test.returncode == 0 and b"socket(" in control.read_bytes(), "network tracing unavailable")
    args = inputs(root)
    base = None
    measurements = []
    start = datetime.now(timezone.utc).isoformat()
    for i in range(5 + TARGET):
        out = root / f"run-{i}.md"
        # A fresh time(1) invocation would also count time's own setup.
        # Use the kernel's per-child high-water mark, never a rolling peak.
        call = [binary, *args, "--out", out]
        t0 = time.perf_counter_ns()
        if linux:
            with tempfile.TemporaryFile() as stdout, tempfile.TemporaryFile() as stderr:
                proc = subprocess.Popen(call, stdout=stdout, stderr=stderr, env={},
                                        stdin=subprocess.DEVNULL)
                try:
                    signal.alarm(15)
                    _, status, usage = os.wait4(proc.pid, 0)
                except BaseException:
                    proc.kill()
                    proc.wait()
                    raise
                finally:
                    signal.alarm(0)
                proc.returncode = os.waitstatus_to_exitcode(status)
                elapsed = time.perf_counter_ns() - t0
                stdout.seek(0)
                stderr.seek(0)
                observed = stdout.read(), stderr.read()
                rss = usage.ru_maxrss
        else:
            proc = subprocess.run(call, capture_output=True, timeout=15, check=False)
            elapsed = time.perf_counter_ns() - t0
            rss = None
            observed = proc.stdout, proc.stderr
        require(proc.returncode == 0 and observed == (b"AUDIT: PASS\n", b""), "wrong outcome")
        raw = out.read_bytes()
        require(MARKER not in raw and b"Result: **PASS**" in raw and
                raw.count(b"| PASS | PASS |") == 10, "leak or incomplete report")
        if base is None:
            base = raw
        require(raw == base, "report bytes differ")
        measurements.append(dict(warmup=i < 5, duration_ns=elapsed, peak_rss_kib=rss))

    if not diagnostic:
        trace = root / "network.trace"
        out = root / "trace.md"
        probe = subprocess.run([*tracing, trace, binary, *args, "--out", out], capture_output=True,
                               timeout=20, check=False, env={})
        require(probe.returncode == 0 and out.read_bytes() == base and
                not trace.read_bytes().strip(), "network syscall or failed trace")
    samples = measurements[5:]
    p95 = sorted(row["duration_ns"] for row in samples)[ceil(TARGET * .95) - 1]
    peak = max(row["peak_rss_kib"] for row in samples) if linux else None
    within_limits = p95 <= 2_000_000_000 and peak is not None and 0 < peak <= 128 * 1024
    return dict(scope="diagnostic" if diagnostic else "linux measurement; verify 2 vCPU / 4 GiB / SSD separately",
                measured_at=start, platform=platform.platform(), binary=digest(binary.read_bytes()),
                report=digest(base), same_report_bytes=len(measurements), network_trace="NOT_RUN" if diagnostic else "zero network calls",
                cache="newly written fixture, warm filesystem cache after 5 warmups", measurements=measurements,
                p95_ns=p95, peak_kib=peak, status="UNQUALIFIED" if diagnostic else "PASS" if within_limits else "FAIL")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("--diagnostic", action="store_true", help="timing and repeatability only")
    parser.add_argument("--strace", type=Path, default=Path("/usr/bin/strace"),
                        help="absolute path to the trusted system call tracer")
    args = parser.parse_args()
    try:
        with tempfile.TemporaryDirectory(prefix="argus bench ") as tmp:
            report = measure(args.binary.resolve(strict=True), Path(tmp).resolve(), args.diagnostic, args.strace)
        print(json.dumps(report, indent=2))
        sys.exit(1 if report["status"] == "FAIL" else 0)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        print("BLOCKED", exc, file=sys.stderr)
        sys.exit(2)
