#!/usr/bin/env python3
"""Check discovery as well as execution. Catalog changes require review."""
import json
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]


def catalog(name):
    items = (ROOT / "scripts" / name).read_text(encoding="utf-8").splitlines()
    if not items or len(items) != len(set(items)) or not all(items):
        raise ValueError("invalid test catalog")
    return set(items)


def tests(suite):
    for entry in suite:
        if isinstance(entry, unittest.TestSuite):
            yield from tests(entry)
        else:
            yield entry.id()


def python_tests():
    expected = catalog("python-tests.txt")
    suite = unittest.defaultTestLoader.discover(str(ROOT / "scripts"))
    names = list(tests(suite))
    if set(names) != expected or len(names) != len(expected) or len(expected) < 24:
        raise ValueError("Python inventory mismatch: " + repr(sorted(set(names) ^ expected)))
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return int(not result.wasSuccessful() or result.testsRun != len(expected) or
               bool(result.skipped or result.expectedFailures or result.unexpectedSuccesses))


def go_tests(go):
    module = (ROOT / "go.mod").read_text().splitlines()[0].split()[1]
    expected = catalog("public-go-tests.txt")
    packages = sorted({"./" + x.split(":")[0] for x in expected})
    selected = sorted({x.split(":")[1] for x in expected})
    command = [go, "test", "-mod=vendor", "-count=1", "-json",
               "-run", "^(" + "|".join(selected) + ")$", *packages]
    result = subprocess.run(command, cwd=ROOT, stdout=subprocess.PIPE, timeout=300)
    completed, finished = set(), set()
    for line in result.stdout.splitlines():
        event = json.loads(line)
        if event["Action"] in {"fail", "skip"}:
            raise ValueError("Go failure/skip: " + str(event.get("Test", event.get("Package"))))
        if event["Action"] != "pass":
            continue
        key = event["Package"].removeprefix(module + "/")
        if "Test" not in event:
            finished.add("./" + key)
        elif "/" not in event["Test"]:
            name = key + ":" + event["Test"]
            if name in completed:
                raise ValueError("duplicate completion: " + name)
            print("PASS", name)
            completed.add(name)
    if result.returncode or completed != expected or finished != set(packages):
        raise ValueError("Go inventory mismatch: " + repr(sorted(completed ^ expected)))
    print(f"Public Go checks: {len(completed)} top-level tests in {len(finished)} packages")
    return 0


if __name__ == "__main__":
    if len(sys.argv) == 1:
        sys.exit(python_tests())
    if len(sys.argv) == 3 and sys.argv[1] == "--go":
        sys.exit(go_tests(sys.argv[2]))
    sys.exit(2)
