"""Offline invariants, runnable without a checkout of any submodule."""
import base64
import copy
from hashlib import sha256
import json
import unittest

import check_sdk as gate


def registry(schemas):
    record = {
        "source_repository": "https://github.com/Animus-OSC/argus-connection",
        "source_commit": gate.CORE,
        "sdk_version": gate.SDK,
        "dialect": "https://json-schema.org/draft/2020-12/schema",
        "sha256": {name: sha256(schemas[name]).hexdigest() for n in gate.NAMES
                   for name in [n + ".schema.json"]},
    }
    return (json.dumps(record, indent=2) + "\n").encode()


class SDKCompatibility(unittest.TestCase):
    def setUp(self):
        self.raw = gate.contracts(gate.ROOT / "schemas")
        self.registry = registry(self.raw)
        self.schemas = gate.compare(self.registry, self.raw)

    def test_order_and_dialect(self):
        self.assertEqual(tuple(self.schemas)[:4], ("task-v1", "plan-v1", "receipt-v1", "outcome-v1"))
        self.assertEqual(tuple(self.schemas)[4:], ("audit-plan-v1", "audit-results-v1"))
        for schema in self.schemas.values():
            self.assertEqual(schema["$schema"], "https://json-schema.org/draft/2020-12/schema")

    def test_every_byte_counts_even_if_json_equivalent(self):
        for key, data in self.raw.items():
            with self.subTest(key=key):
                changed = {**self.raw, key: data[:-1] + b" "}
                self.assertEqual(gate.parse(data), gate.parse(changed[key]))
                with self.assertRaisesRegex(ValueError, "schema drift"):
                    gate.compare(self.registry, changed)
                with self.assertRaisesRegex(ValueError, "registry"):
                    gate.compare(registry(changed), changed)

    def test_only_reviewed_schemas(self):
        with self.assertRaises(ValueError):
            gate.compare(self.registry, {**self.raw, "other.schema.json": b"{}"})
        del self.raw["audit-results-v1.schema.json"]
        with self.assertRaises(ValueError):
            gate.compare(self.registry, self.raw)

    def test_no_duplicate_fields(self):
        with self.assertRaises(ValueError):
            gate.parse(b'{"sha256":{"plan":"a","plan":"b"}}')

    def test_corpus_and_audit_coverage(self):
        cases = list(gate.vectors(self.schemas))
        self.assertGreaterEqual(len(cases), 160)
        self.assertGreaterEqual(sum(n == "receipt-v1" for n, *_ in cases), 88)
        for name in self.schemas:
            self.assertEqual({ok for n, _, _, ok in cases if n == name}, {True, False})
        example, = [data for n, label, data, ok in cases if label == "missing e2e" and ok]
        self.assertNotIn("e2e", [stage["stage_id"] for stage in example["stages"]])
        self.assertEqual(example["plan_sha256"], gate.PLAN)

    def test_record_integrity(self):
        payload = b"content"
        digest = base64.urlsafe_b64encode(sha256(payload).digest()).rstrip(b"=")
        line = b"file,sha256=" + digest + b",7\n"
        record = line + b"RECORD,,\n"
        gate.verify_record({"file": payload, "RECORD": record}, "RECORD")
        for bad in (line, line + record, record.replace(b",7", b",6"), record.replace(digest, b"0")):
            with self.assertRaises(ValueError):
                gate.verify_record({"file": payload, "RECORD": bad}, "RECORD")

    def test_module_boundaries(self):
        lock = gate.parse((gate.ROOT / "modules.lock.json").read_bytes())
        commit, = [m["sha"] for m in lock["modules"] if m["path"] == "modules/sdk"]
        gate.check_modules(lock, commit)
        with self.assertRaises(ValueError):
            gate.check_modules(lock, "0" * 40)
        for change in (dict(visibility="public"), dict(url="https://example.org/replaced")):
            bad = copy.deepcopy(lock)
            next(m for m in bad["modules"] if m["visibility"] == "private").update(change)
            with self.assertRaises(ValueError):
                gate.check_modules(bad, commit)
        lock["modules"].append(lock["modules"][0])
        with self.assertRaises(ValueError):
            gate.check_modules(lock, commit)


if __name__ == "__main__":
    unittest.main()
