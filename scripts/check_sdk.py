#!/usr/bin/env python3
"""Compare reviewed SDK sources, a wheel and the core without importing wheel code."""
import argparse
import base64
import csv
from email.parser import BytesParser
from hashlib import sha256
import importlib.metadata
import io
import json
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples/audit-finalizer"
NAMES = ("task-v1", "plan-v1", "receipt-v1", "outcome-v1", "audit-plan-v1", "audit-results-v1")
LOCK = "80bfcbe0e8cc70f8a53d252a24260b27747b141b8c558f43eb3c6524adc359c3"
SDK = "0.2.0"
CORE = "08828343efa3d2fa86ef4edb00b591327399b382"
PLAN = "sha256:76028d172f4a5e95c17f4c8485bf6dab4b74a179055af72d11907917fa86a053"
GATE = runpy.run_path(str(ROOT / "scripts/verify-receipt-schema.py"))


def require(ok, message):
    if not ok:
        raise ValueError(message)


def parse(raw):
    return json.loads(raw.decode("utf-8"), object_pairs_hook=GATE["unique_object"])


def contracts(folder):
    return {p.name: p.read_bytes() for p in folder.glob("*.schema.json")}


def compare(raw, schemas):
    require(sha256(raw).hexdigest() == LOCK, "contract registry changed")
    lock = parse(raw)
    expected = [name + ".schema.json" for name in NAMES]
    require(lock["source_commit"] == CORE and lock["sdk_version"] == SDK, "wrong version")
    require(list(lock["sha256"]) == expected and set(schemas) == set(expected), "wrong schema set")
    for name in expected:
        require(sha256(schemas[name]).hexdigest() == lock["sha256"][name], "schema drift: " + name)
    return {name: parse(schemas[name + ".schema.json"]) for name in NAMES}


def verify_record(files, record):
    rows = list(csv.reader(io.StringIO(files[record].decode("utf-8"))))
    require(len(rows) == len(files) and {r[0] for r in rows} == set(files), "bad RECORD inventory")
    for name, digest, size in rows:
        if name == record:
            require(not digest and not size, "RECORD must not hash itself")
            continue
        data = files[name]
        value = base64.urlsafe_b64encode(sha256(data).digest()).rstrip(b"=").decode()
        require((digest, size) == ("sha256=" + value, str(len(data))), "bad RECORD checksum")


def bundle(sdk, wheel):
    package = sdk / "python/src/argus_sdk"
    raw = (sdk / "contracts.lock.json").read_bytes()
    core = contracts(ROOT / "schemas")
    schemas = compare(raw, core)
    require(contracts(package / "schemas") == core, "SDK source schemas differ from core")
    require((package / "contracts.lock.json").read_bytes() == raw, "source registry mismatch")
    info = f"animus_argus_sdk-{SDK}.dist-info/"
    check = {"argus_sdk/schemas/" + name: data for name, data in core.items()}
    for name in ("LICENSE", "NOTICE"):
        check[info + "licenses/" + name] = (sdk / name).read_bytes()
    for name in ("__init__.py", "__main__.py", "contracts.py", "contracts.lock.json", "py.typed"):
        check["argus_sdk/" + name] = (package / name).read_bytes()
    inventory = set(check) | {info + n for n in ("METADATA", "WHEEL", "RECORD", "top_level.txt")}
    require(wheel.name == f"animus_argus_sdk-{SDK}-py3-none-any.whl", "wrong wheel name")
    with zipfile.ZipFile(wheel) as z:
        require(sorted(z.namelist()) == sorted(inventory), "unexpected, missing or duplicate wheel paths")
        require(all(f.file_size <= 65536 for f in z.infolist()), "oversized wheel member")
        files = {name: z.read(name) for name in inventory}
    verify_record(files, info + "RECORD")
    for name, data in check.items():
        require(files[name] == data, "wheel differs: " + name)
    metadata = BytesParser().parsebytes(files[info + "METADATA"])
    for key, value in (("Name", "animus-argus-sdk"), ("Version", SDK), ("License-Expression", "Apache-2.0")):
        require(metadata.get_all(key) == [value], "wrong metadata: " + key)
    require("Requires-Dist" not in metadata, "unexpected runtime dependency")
    require(BytesParser().parsebytes(files[info + "WHEEL"]).get_all("Tag") == ["py3-none-any"], "wrong tag")
    return schemas


def vectors(schemas):
    corpus = parse((ROOT / "pkg/evidence/testdata/receipt-wire-v1.json").read_bytes())
    GATE["validate_corpus"](schemas["receipt-v1"], corpus)
    require(len(corpus["cases"]) >= 88, "truncated receipt corpus")
    for case in corpus["cases"]:
        yield "receipt-v1", case["name"], GATE["materialize"](corpus, case), case["schema_valid"]
    task = dict(version="argus.task/v1", task_id="test", tenant_id="t", project_id="p",
                source_sha="a" * 40, idempotency_key="once", signature="0" * 64)
    operation = dict(version="argus.plan/v1", operations=[dict(id="synthetic-python-unit/v1")])
    plan = parse((EXAMPLE / "plan.json").read_bytes())
    results = parse((EXAMPLE / "results-pass.json").read_bytes())
    for name, data in (("task-v1", task), ("plan-v1", operation),
                       ("audit-plan-v1", plan), ("audit-results-v1", results)):
        yield name, "valid", data, True
        yield name, "wrong version", dict(data, version=data["version"] + ".1"), False
        yield name, "extra key", dict(data, extra=None), False
        for key in data:
            yield name, "missing " + key, {k: v for k, v in data.items() if k != key}, False
            yield name, "null " + key, dict(data, **{key: None}), False
    yield "plan-v1", "second operation", dict(operation, operations=operation["operations"] * 2), False
    yield "audit-plan-v1", "operation as audit", operation, False
    yield "audit-results-v1", "empty", dict(results, stages=[]), True
    yield "audit-results-v1", "missing e2e", parse((EXAMPLE / "results-incomplete.json").read_bytes()), True
    first = results["stages"][0]
    for key, bad in (("checks_run", True), ("checks_run", 0), ("exit_code", None),
                     ("exit_code", 1), ("evidence", []), ("state", "UNKNOWN")):
        yield "audit-results-v1", f"bad {key} {bad}", dict(results, stages=[dict(first, **{key: bad})]), False
    for state in ("PASS", "FAIL", "BLOCKED", "UNCERTAIN", "NOT_RUN"):
        completed = state in ("PASS", "FAIL")
        receipt = corpus["bases"][state.lower() if completed else "pass"]
        yield "outcome-v1", state + " with evidence", dict(state=state, evidence=receipt), completed
        yield "outcome-v1", state + " without evidence", dict(state=state), not completed


def validate(schemas, cases):
    from jsonschema import Draft202012Validator, FormatChecker
    from referencing import Registry, Resource

    for spec in (ROOT / "pkg/evidence/schema-requirements.txt").read_text().splitlines():
        if spec and not spec.startswith("#"):
            package, version = spec.split("==")
            require(importlib.metadata.version(package) == version, "unpinned schema validator dependency")
    formats = FormatChecker()
    require(not formats.conforms("2026-02-30T00:00:00Z", "date-time"), "inactive date-time checker")
    # Offline resolution only, including outcome-v1's relative reference to receipt-v1.
    registry = Registry().with_resources((s["$id"], Resource.from_contents(s)) for s in schemas.values())
    validators = {}
    for name, schema in schemas.items():
        Draft202012Validator.check_schema(schema)
        validators[name] = Draft202012Validator(schema, registry=registry, format_checker=formats)
    for name, label, data, expected in cases:
        require(validators[name].is_valid(data) == expected, name + ": " + label)


def validate_ajv(node, schemas, cases):
    """Independent candidate cross-check. Never substitutes for the Python release gate."""
    program = """
    const {schemas, cases} = JSON.parse(require('fs').readFileSync(0, 'utf8'));
    if (require('ajv/package.json').version !== '8.20.0' ||
        require('ajv-formats/package.json').version !== '3.0.1') process.exit(2);
    const Validator = require('ajv/dist/2020').default;
    const ajv = new Validator({strictTypes: false});
    require('ajv-formats')(ajv);
    for (const schema of Object.values(schemas)) ajv.addSchema(schema);
    const dateTime = ajv.compile({type: 'string', format: 'date-time'});
    if (dateTime('2026-02-30T00:00:00Z') || !dateTime('2026-02-28T00:00:00Z')) process.exit(2);
    for (const [name, label, data, expected] of cases) {
        if (ajv.getSchema(schemas[name].$id)(data) !== expected) throw Error(name + ' ' + label);
    }
    console.log(cases.length);
    """
    with tempfile.TemporaryDirectory() as clean:
        result = subprocess.run([node.resolve(strict=True), "-e", program], cwd=clean, check=True,
                                input=json.dumps(dict(schemas=schemas, cases=cases)).encode(),
                                stdout=subprocess.PIPE, timeout=30)
    require(result.stdout.strip() == str(len(cases)).encode(), "incomplete Ajv verification")


def examples(argus):
    with tempfile.TemporaryDirectory(prefix="argus sdk ") as work:
        for case, status, code in (("pass", "PASS", 0), ("incomplete", "BLOCKED", 2)):
            report = Path(work).resolve() / (case + ".md")
            result = subprocess.run([argus, "audit", "--plan", EXAMPLE / "plan.json", "--plan-sha256", PLAN,
                                     "--results", EXAMPLE / f"results-{case}.json", "--artifacts",
                                     EXAMPLE / "evidence", "--out", report], cwd=work, capture_output=True, timeout=20)
            require(result.returncode == code and result.stdout.decode().strip() == "AUDIT: " + status,
                    "wrong CLI outcome: " + case)
            text = report.read_text(encoding="utf-8")
            require("Result: **" + status + "**" in text.splitlines(), "wrong report verdict")
            if case == "incomplete":
                require("| e2e | NOT_RUN | NOT_RUN |" in text, "missing e2e explanation")


def check_modules(lock, commit):
    require(lock["schema"] == "argus.repository-modules/v1", "unknown modules format")
    expected = {
        "modules/sdk": ("argus-sdk", "public"),
        "examples/datalab-sdk": ("animus-datalab-sdk", "public"),
        "modules/cloud": ("argus-cloud", "private"),
        "modules/enterprise": ("argus-enterprise", "private"),
        "testbeds/datalab": ("animus-ml-datalab", "private"),
        "research/argus-rd": ("argus", "private"),
    }
    records = {item["path"]: item for item in lock["modules"]}
    require(len(records) == len(lock["modules"]) and records.keys() == expected.keys(),
            "duplicate, extra or absent module")
    for path, (repo, visibility) in expected.items():
        module = records[path]
        require((module["repository"], module["visibility"]) == (repo, visibility), "module scope drift")
        require(module["url"] == f"https://github.com/Animus-OSC/{repo}.git", "unexpected module URL")
    require(records["modules/sdk"]["sha"] == commit, "SDK pin mismatch")
    require(records["examples/datalab-sdk"]["sha"] == "836c8dabf1899aec173ad2c240dfaa8b4968a297",
            "DataLab profile pin mismatch")


def pins(sdk):
    def git(path, *args):
        return subprocess.check_output(["git", "-C", path, *args], text=True, timeout=15).strip()

    require(not git(sdk, "status", "--porcelain"), "dirty SDK")
    require(not git(ROOT, "status", "--porcelain"), "dirty core")
    commit = git(sdk, "rev-parse", "HEAD")
    require(commit != "b88c23f6a60a6b1c27bd662cf31656501df9b9c3", "four-contract SDK still pinned")
    lock = parse((ROOT / "modules.lock.json").read_bytes())
    check_modules(lock, commit)
    paths = sorted(module["path"] for module in lock["modules"])
    entries = git(ROOT, "ls-files", "--stage").splitlines()
    require(sorted(line.split("\t", 1)[1] for line in entries if line.startswith("160000 ")) == paths,
            "unexpected gitlink set")
    config = git(ROOT, "config", "-f", ".gitmodules", "--get-regexp", r"^submodule\..*\.path$").splitlines()
    require(sorted(line.split(" ", 1)[1] for line in config) == paths, "unexpected submodule set")
    subprocess.run([sys.executable, "-I", ROOT / "scripts/bootstrap_modules.py", "--check"],
                   check=True, capture_output=True, timeout=30)
    return commit


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sdk", type=Path, default=ROOT / "modules/sdk")
    parser.add_argument("--wheel", type=Path, required=True)
    parser.add_argument("--argus", type=Path, required=True, help="trusted candidate binary")
    parser.add_argument("--candidate", action="store_true", help="pre-integration only, omit gitlink check")
    parser.add_argument("--node", type=Path, help="candidate only: use a trusted Node with Ajv in NODE_PATH")
    args = parser.parse_args()
    if args.node and not args.candidate:
        parser.error("Ajv cross-check requires --candidate")
    try:
        schemas = bundle(args.sdk, args.wheel)
        cases = list(vectors(schemas))
        if args.node:
            validate_ajv(args.node, schemas, cases)
        else:
            validate(schemas, cases)
        examples(args.argus.resolve(strict=True))
        commit = None if args.candidate else pins(args.sdk)
        print(json.dumps(dict(status="PASS", scope="contract interoperability", sdk=SDK,
                              source_contracts=CORE, sdk_commit=commit,
                              validator="ajv 8.20.0 + ajv-formats 3.0.1" if args.node else "jsonschema 4.26.0",
                              gitlinks="NOT_RUN" if args.candidate else "PASS", cases=len(cases),
                              wheel_sha256=sha256(args.wheel.read_bytes()).hexdigest(),
                              argus_sha256=sha256(args.argus.read_bytes()).hexdigest())))
    except (ImportError, importlib.metadata.PackageNotFoundError, ValueError, OSError, KeyError,
            TypeError, IndexError, zipfile.BadZipFile, subprocess.SubprocessError) as exc:
        print("SDK compatibility BLOCKED:", exc, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
