# Argus SDK interoperability

The Python SDK distributes JSON Schema documents. It can run offline with no additional
runtime packages. [DataLab SDK](SDK-UNIT-PROFILE.md) is a different project exercised
by a controlled client test profile.

| Core target | Python distribution | Source | Format coverage |
|---|---|---|---|
| Original synthetic demo | animus-argus-sdk 0.1.0 | [b88c23f](https://github.com/Animus-OSC/argus-sdk/tree/b88c23f6a60a6b1c27bd662cf31656501df9b9c3) | First four v1 contracts |
| Argus 0.1.0 candidate | animus-argus-sdk 0.2.0 candidate | [Six contracts at 08828343](https://github.com/Animus-OSC/argus-connection/tree/08828343efa3d2fa86ef4edb00b591327399b382/schemas) | Same four, followed by audit-plan-v1 and audit-results-v1 |

**Integration pending.** The original SDK gitlink still selects the four-schema bootstrap.
The candidate wheel can be checked locally. A published six-contract SDK revision, an updated
gitlink and lockfile, and an independent release check remain required. Retain the SDK SHA
and wheel digest in the release verification record. A tree hash cannot identify a commit.

## What is stable

`contract_names()` returns the names in the table below. Consumers that unpack the original
tuple into four variables should request contracts by name or test membership.
`load_schema(name)` rejects unknown names. A breaking change requires a new versioned name,
parallel old and new samples and a migration guide. Keep existing operation IDs and JSON keys.
The canonical GitHub repository is `Animus-OSC/argus-connection`. The Go module name comes
from `go.mod`. Historical `$id` values, including `argus-open`, identify schemas. They do
not instruct a resolver to contact a server.

| Name | SHA-256 of exact UTF-8 LF bytes in `schemas/<name>.schema.json` |
|---|---|
| task-v1 | `d8a514c5fd3244d4f2ae7c3f281af3026ce2ad95db2cd371c20800770440f7ae` |
| plan-v1 | `17590b47e273341d96c76a932edb5169fa8fd1433dd59c9bb13ace6402c39fcb` |
| receipt-v1 | `6955a098441e12b485b8470d055504e1a81b8e390a299b50f391847b4bdf3b1e` |
| outcome-v1 | `9b37b31e79cb0a8bc1b948502ae0c70884a4c813f9a27c79673ae188e9292d06` |
| audit-plan-v1 | `57e3f0a0dafe552ac5086bc0d61814db040531e2051054b088397070526323cc` |
| audit-results-v1 | `df1d3b595805703f132ab8bc5919a69279f4f4401672a1bce65e968cde6d9e76` |

The independent expected digest of the SDK's `contracts.lock.json` is
`80bfcbe0e8cc70f8a53d252a24260b27747b141b8c558f43eb3c6524adc359c3`.
The bundle also stores a copy for corruption checks. Verify origin separately.

## Reproduce a candidate check

Use a reviewed core checkout, the six-contract SDK checkout and a trusted binary. For the
local pre-integration patch, start from a clean checkout at `b88c23f` with
`git -c core.autocrlf=false clone` and run `git -c core.autocrlf=false apply --check /path/to/sdk-v020.patch`
and then `git -c core.autocrlf=false apply /path/to/sdk-v020.patch`.
Keep all files in LF form. Run the following in Bash from the core directory with Python 3.12,
venv, pip, setuptools 84.2.1 and the exact [test-only schema stack](../pkg/evidence/schema-requirements.txt)
already provisioned. The temporary build copy keeps the SDK checkout clean.

```bash
set -eu
sdk="$(cd ../sdk && pwd -P)"
argus="$(pwd -P)/argus"
work=$(mktemp -d)
mkdir "$work/empty"
cp -R "$sdk/python" "$work/python"
PYTHONPATH="$sdk/python/src" python3 -B -m unittest discover -s "$sdk/python/tests" -v
SOURCE_DATE_EPOCH=1704067200 python3 -I -m pip wheel --no-index --no-deps --no-cache-dir \
  --no-build-isolation --wheel-dir "$work" "$work/python"
wheel="$work/animus_argus_sdk-0.2.0-py3-none-any.whl"
python3 -m venv "$work/env"
(
  cd "$work/empty"
  py="$work/env/bin/python"
  "$py" -I -m pip install --no-index --no-deps --no-cache-dir "$wheel"
  "$py" -I -B -m unittest discover -s "$sdk/python/tests" -v
  "$py" -I -B -m argus_sdk
)
python3 -I -B scripts/check_sdk.py --candidate --sdk "$sdk" --wheel "$wheel" --argus "$argus"
```

For an independent candidate cross-check, use a trusted Node installation with Ajv 8.20.0
and ajv-formats 3.0.1 in `NODE_PATH` and add `--node /absolute/path/to/node` to the last
command. This mode uses the same structural cases and only works with `--candidate`.
It leaves the pinned Python qualification untested.

## Read the result

The verifier checks package inventory, wheel RECORD hashes, metadata, licenses, source files,
registry and all six core files. The structural matrix includes the shared receipt cases,
valid and missing fields, unsupported versions, operation limits, outcome evidence rules
and both public examples. Schema lookups use an offline registry. The outcome document
resolves its relative reference to the packaged receipt.

Both audit examples pass structural validation. The finalizer compares each with an approved
plan and checks local files. It returns PASS and 0 for the full case, BLOCKED and 2 with
`e2e / NOT_RUN` for the incomplete one. See [audit semantics](AUDIT-CONTRACT.md).
Receipt verification separately rejects duplicates, aliases, malformed wire data, time or
state inconsistencies and digest errors. The [shared receipt corpus](../pkg/evidence/SCHEMA-TESTS.md)
records separate schema, decoder and verifier expectations. An unkeyed digest cannot
authenticate a producer.

## Release gate

After the SDK revision exists, pin that exact commit in `modules/sdk` and `modules.lock.json`.
Keep the DataLab profile at `836c8dabf1899aec173ad2c240dfaa8b4968a297`.
Use a clean core checkout and initialized public SDK, a wheel built outside both checkouts,
and the exact release binary. Repeat the installed tests above and run the following.

```bash
python3 -I -B scripts/verify-receipt-schema.py
python3 -I -B scripts/check_sdk.py --wheel "$wheel" --argus "$argus"
```

Release mode checks Git cleanliness, module visibility, pinned SDK and DataLab SHAs, configured
URLs and gitlinks. It refuses the bootstrap pin. A candidate result reports
`gitlinks=NOT_RUN` and cannot qualify a release. Require independent review of the tested
commits, artifact provenance and the actual published bytes.
