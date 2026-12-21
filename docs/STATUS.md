# Implementation status

Public development candidate for Linux x86-64. **Release blocked.** This tree supplies code and repeatable checks. A release needs evidence for a single approved commit and binary.

The CLI includes help, build identity and strict option handling. Evidence exports use private files and no-replace publication. The SDK candidate has six contracts. The existing published SDK pin has four. The [integration check](SDK-COMPATIBILITY.md) refuses this mismatch in release mode.

The [qualification record](QUALIFICATION.md) still requires native Go 1.26.10, sandbox probes, full race and vet runs, schema tooling, the SDK profile, independent performance and user trials, real application evidence, independent reviews and authenticated distribution checks. Public CI is a smaller check. The release workflow can only build and compare assets. No release, protection settings or hosted checks are asserted.

- IMPLEMENTED: synthetic CLI/fake model/closed operation catalog/fixed-fixture worker, local ledger and optional caller-supplied Temporal adapter.
- IMPLEMENTED: strict receipt JSON contract and permanent wire/schema regressions; unkeyed hashes still do not authenticate producers.
- IMPLEMENTED: local audit finalization of a pinned expected plan, caller observations and bounded artifact integrity.
- IMPLEMENTED: separate datalab-sdk-unit/v1 profile for one reviewed public SDK commit and 33 unit test identities, with automatic audit.md. This is local client/mock/file-I/O testing, not DataLab service/ML/userspace E2E.
- BLOCKED: authenticated worker/artifact provenance, arbitrary or hostile projects, multi-tenant isolation, distributed fencing/reconciliation, durable recovery and host-wide quotas.
- NOT_RUN / NOT_IMPLEMENTED: live Ollama, network SDK/MCP/Cloud services, hosted provider admission/compatibility, DataLab service E2E, production and general model/hardware compatibility.
- REPOSITORY BOUNDARIES: private optional modules do not supply missing core permissions; the pinned SDK PR18 candidate remains explicitly unmerged/unreleased.

Clean-source tests and exact source hashes belong to their PR evidence. Local profile PASS is scoped to the reviewed unit suite. See [implementation plan](IMPLEMENTATION-PLAN.md), [audit contract](AUDIT-CONTRACT.md) and [SDK unit profile](SDK-UNIT-PROFILE.md).
