# Implementation status

[Argus 0.1.0 RC 1](https://github.com/Animus-OSC/argus-connection/releases/tag/v0.1.0-rc.1) is available for evaluation on Linux x86-64.
The assets were built locally from commit `bdaa654de3c3ae9809b8c06767431c346b2b2d08`.
The CLI reports `0.1.0` and the commit. The release tag is `v0.1.0-rc.1`.
Stable qualification and hosted build attestations remain pending.

The public submodule and lockfile pin [Python SDK 0.2.0](https://github.com/Animus-OSC/argus-sdk/releases/tag/v0.1.0-rc.1) with all six schemas.
See [SDK integration](SDK-COMPATIBILITY.md) for the exact revision and verification steps.
The release workflow builds and compares assets with read-only permissions.

[Qualification](QUALIFICATION.md) and [security checks](SECURITY-CHECKS.md)
must be tied to an exact revision and binary. Local results are separate
from hosted checks, independent review, user trials and release attestations.

- IMPLEMENTED: synthetic CLI/fake model/closed operation catalog/fixed-fixture worker, local ledger and optional caller-supplied Temporal adapter.
- IMPLEMENTED: strict receipt JSON contract and permanent wire/schema regressions; unkeyed hashes still do not authenticate producers.
- IMPLEMENTED: local audit finalization of a pinned expected plan, caller observations and bounded artifact integrity.
- IMPLEMENTED: separate datalab-sdk-unit/v1 profile for one reviewed public SDK commit and 33 unit test identities, with automatic audit.md. This is local client/mock/file-I/O testing, not DataLab service/ML/userspace E2E.
- BLOCKED: authenticated worker/artifact provenance, arbitrary or hostile projects, multi-tenant isolation, distributed fencing/reconciliation, durable recovery and host-wide quotas.
- NOT_RUN / NOT_IMPLEMENTED: live Ollama, network SDK/MCP/Cloud services, hosted provider admission/compatibility, DataLab service E2E, production and general model/hardware compatibility.
- REPOSITORY BOUNDARIES: private optional modules do not supply missing core permissions; the pinned DataLab SDK PR18 candidate remains explicitly unmerged/unreleased.

Clean-source tests and exact source hashes belong to their PR evidence. Local profile PASS is scoped to the reviewed unit suite. See [implementation plan](IMPLEMENTATION-PLAN.md), [audit contract](AUDIT-CONTRACT.md) and [SDK unit profile](SDK-UNIT-PROFILE.md).
