# Verify a receipt

A completed demo emits an outcome on stdout and an envelope in the requested file. Keep the envelope hash in a trusted run record separate from the file. The public synthetic key cannot authenticate an executor.

```bash
set -euo pipefail
work=$(mktemp -d)
./argus demo --state-dir "$work/state" --out "$work/receipt.json" > "$work/outcome.json"
expected=$(python3 -I -c 'import json,sys; print(json.load(sys.stdin)["evidence"]["sha256"])' < "$work/outcome.json")
./argus verify --receipt "$work/receipt.json" --sha256 "$expected"
```

Use a prepared non-root Linux host for this example. Python parses the demo output here. Verification on its own requires only the binary and a regular local file. A real integrator records the expected digest before handing the file to another party. Never obtain it from an untrusted envelope.

The v1 integrity digest covers Go JSON serialization of the typed nested receipt. Hashing the formatted outer JSON gives a different value. The maximum envelope size is 64 KiB. Field names are exact and every required value must be present and non-null. Timestamps use Go RFC 3339 UTC or numeric offsets, a decimal point when fractional, and at most nine fractional digits. Reject excess precision to avoid rounding a later start into an earlier finish.

| Evidence | Process result | Interpretation |
|---|---|---|
| Consistent PASS with matching external digest | VERIFIED, 0 | Successful test result recorded |
| Consistent FAIL with matching external digest | VERIFIED, 0 | The recorded test failed |
| Empty suite, null exit, invalid interval, changed digest or extra JSON | 2 | Reject evidence |

After a lost completion preserve the ledger and original run ID. Resolve its state with the trusted operator before considering a new task. Never delete the ledger to force execution. The shared [wire corpus](../pkg/evidence/testdata/receipt-wire-v1.json) records distinct schema, decoding and verification expectations.
