# Local qualification of a candidate

This procedure requires an approved, clean, complete clone on an isolated non-root Linux amd64 machine with Go 1.26.12, a C compiler, Python 3.12, Git, Bubblewrap, util-linux, iproute2 and strace. Prepare the public SDK, client clone, pinned schema environment and tool inputs independently. Keep outputs outside the source tree. Do not enable private submodules.

## Toolchain choice

The original specification freezes Go 1.26.10 for reference tests.
Run the full offline and SDK suites with that compiler in addition to the
release compiler. Record the two results separately. The release packager
and security scanner require 1.26.12 because the older standard library
has outstanding advisories. The accompanying dependency update selects
x/net v0.64.0 and its minimum x/sys, x/sync and x/text versions.
The reference build is ineligible for distribution. Record approval of
this toolchain change before announcing conformance to the specification.

## Check the source and reviewed execution profiles

```bash
set -euo pipefail
umask 077
test "$(git rev-parse HEAD)" = "$CORE_SHA"
test -z "$(git status --porcelain --ignored=matching)"
export GOPROXY=off GOSUMDB=off GOTOOLCHAIN=local GOENV=off GOWORK=off
export ARGUS_GO_BIN=/opt/go1.26.12/bin/go
export ARGUS_PROFILE_SDK_REPO=/srv/qa/sdk-clone
bash scripts/verify-offline.sh
bash scripts/verify-sdk-profile.sh
"$SCHEMA_PYTHON" -B scripts/verify-receipt-schema.py
"$SCHEMA_PYTHON" -B scripts/check_sdk.py --wheel "$SDK_WHEEL" --argus "$ARGUS"
```

Keep stdout, stderr and process statuses for every command. Check the exact inventory in scripts/python-tests.txt, both isolation probes, full Go and race logs, vet and all seven named profile cases. The base CI catalog in scripts/public-go-tests.txt is intentionally narrower. A missing or skipped required test blocks the gate. Security tools use [separate database controls](SECURITY-CHECKS.md).

## Check a trusted binary

Use the binary extracted from the verified archive. Keep its independently approved digest in ARGUS_DIGEST including the sha256 prefix. The reserved output path PROFILE_OUT must be new and outside the source. Use a trusted test clone. The following commands run in fresh network namespaces. Do not retry an interrupted operation until reconciled.

```bash
unshare --user --map-current-user --net -- python3 -B scripts/check_cli.py "$ARGUS"
unshare --user --map-current-user --net -- python3 -B scripts/qualify.py \
  --binary "$ARGUS" --digest "$ARGUS_DIGEST" --commit "$CORE_SHA" \
  --repo "$ARGUS_PROFILE_SDK_REPO" --out "$PROFILE_OUT"
unshare --user --map-current-user --net -- python3 -B scripts/measure.py "$ARGUS"
```

Use a 2 vCPU, 4 GiB SSD host for the performance record. Measure 10 groups and 10 MiB, 5 warmups and 30 runs with fresh files. Record every peak RSS and duration, nearest-rank p95, byte identity, network trace and canary checks. The diagnostic option does not qualify a system. Keep separate evidence for deployment environment, app build hashes, all application groups and browser checks, independent review, reproducibility on a second system, release provenance and five unaided first uses. Never include private records in a public artifact.

## Release boundary

The read-only tag workflow builds and compares two caches on one host. It cannot publish, sign or grant production admission. Before enabling any publishing job, require the protected revision, independent approval, a verified reporting channel, a released SDK pin and every mandatory acceptance record. Review immutable release and protected-tag settings on the host. A build check does not provide these settings.
