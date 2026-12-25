<p align="center">
  <a href="https://github.com/Animus-OSC"><img src="assets/argus.webp" width="100%" alt="ANIMUS OSC · Argus — Offline QA for Linux" /></a>
</p>

<p align="center">
  <a href="#quick-start">Quick start</a> &nbsp;·&nbsp;
  <a href="https://github.com/Animus-OSC/argus-connection/releases/tag/v0.1.0-rc.1">RC 1</a> &nbsp;·&nbsp;
  <a href="https://github.com/Animus-OSC/argus-sdk">SDK</a>
  <br />
  <strong>English</strong> &nbsp;·&nbsp;
  <a href="README.ru.md" lang="ru">Русский</a> &nbsp;·&nbsp;
  <a href="README.ka.md" lang="ka">ქართული</a>
</p>

**Argus checks test results against an approved plan.** Suppose your build passes unit, security and ML checks. The plan also requires an end-to-end test. If its result never arrives, Argus marks `e2e` as `NOT_RUN` and returns `BLOCKED`.

[Argus 0.1.0 RC 1](https://github.com/Animus-OSC/argus-connection/releases/tag/v0.1.0-rc.1) is a **Linux x86-64** pre-release. The Go CLI audits local files offline. Its experimental runners execute only predefined tests.

## Quick start

Use Bash on Linux x86-64 with `curl`, `sha256sum`, `tar`, gzip and `grep`. The [archive](https://github.com/Animus-OSC/argus-connection/releases/download/v0.1.0-rc.1/argus_0.1.0_linux_amd64.tar.gz) includes the binary, schemas and two examples. Only the download needs a connection. No Go installation, model or account is required.

**Before running the binary**, review the [release notes](https://github.com/Animus-OSC/argus-connection/releases/tag/v0.1.0-rc.1) and [build provenance requirements](docs/VERIFY-RELEASE.md). The candidate was built locally and has no hosted attestation. The hash below checks that you downloaded the same archive.

```bash
(
  set -eu
  work=$(mktemp -d)
  cd "$work"
  url=https://github.com/Animus-OSC/argus-connection/releases/download/v0.1.0-rc.1
  file=argus_0.1.0_linux_amd64.tar.gz
  sha=5f12f929b4038a601a3a4dcd48e9f93cc4b1cffe93cf530429633a41b0290b6e
  curl -fsSL "$url/$file" -o "$file"
  printf '%s  %s\n' "$sha" "$file" | sha256sum -c -
  tar -xzf "$file"

  sample="$PWD/examples/audit-finalizer"
  pin=sha256:76028d172f4a5e95c17f4c8485bf6dab4b74a179055af72d11907917fa86a053
  for name in pass incomplete; do
    rc=0
    ./argus audit --plan "$sample/plan.json" --plan-sha256 "$pin" \
      --results "$sample/results-$name.json" --artifacts "$sample/evidence" \
      --out "$PWD/$name.md" || rc=$?
    printf '%s.md  exit %s\n' "$PWD/$name" "$rc"
    grep -F '| e2e |' "$name.md"
  done
)
```

The command prints each report path and its E2E row. Open both Markdown files to compare the evidence checks.

| Same [approved plan](examples/audit-finalizer/plan.json) | E2E row | Verdict | Exit |
| :--- | :--- | :--- | ---: |
| [All four groups passed](examples/audit-finalizer/results-pass.json) | `PASS` | **PASS** | 0 |
| [Three passed, one missing](examples/audit-finalizer/results-incomplete.json) | `NOT_RUN` | **BLOCKED** | 2 |

## Audit your own build

1. **Approve the [plan](schemas/audit-plan-v1.schema.json)** before the run. Record the project, source commit, run ID and required stages. Save the SHA-256 of the exact plan bytes separately from the results.
2. **Collect [observations](schemas/audit-results-v1.schema.json)** in your test runner. For each completed stage, include its exit code, executed check count and at least one evidence file with its digest. Use paths relative to a trusted evidence directory.
3. **Run `argus audit`** with absolute paths and a fresh `--out` file. Substitute your own inputs and trusted `--plan-sha256` in the example above. Argus refuses to overwrite a report.

Argus compares what the runner reported with what it can verify locally. If a file changed, a reported `PASS` can become `BLOCKED`. The file digest cannot establish who ran the tests. See the [audit contract](docs/AUDIT-CONTRACT.md) and [Python SDK](https://github.com/Animus-OSC/argus-sdk) for the exact formats.

### Read the report in CI

The first applicable row determines the overall verdict. Individual failures remain visible.

| Verdict | Exit | What to do |
| :--- | ---: | :--- |
| `UNCERTAIN` | 4 | Find out what finished before retrying an operation with unknown effects. |
| `BLOCKED` | 2 | Check for missing stages, unavailable evidence or a digest mismatch. |
| `FAIL` | 1 | Inspect the failed check in the completed run. |
| `PASS` | 0 | Retain the report alongside the approved plan and evidence digests. |

**Exit 2 can also mean invalid input or a write error.** A report may be absent or incomplete. Keep the [audit exit code](docs/INTEGRATIONS.md#ci-finalization) separate from the result of uploading artifacts.

## Commands

| Command | Scope |
| :--- | :--- |
| `audit` | [Compare results and evidence](docs/REPRODUCE.md) without running project code. |
| `verify` | Check a [typed receipt](docs/RECEIPTS.md) against a trusted digest. A valid receipt for a failed test can return 0. |
| `demo` | Run two fixed Python tests and record the result in a local ledger. |
| `run-profile` | Run the [33 approved DataLab SDK unit tests](docs/SDK-UNIT-PROFILE.md) from a standalone checkout at the pinned revision. |

The last two commands require a [prepared Linux host](docs/QUALIFICATION.md) with non-root namespaces, Bubblewrap, `prlimit`, Git and Python 3.12. Neither accepts arbitrary test commands. Consult [current limits](docs/KNOWN-LIMITATIONS.md) before choosing a workload.

## Development

From the repository root, use Go 1.26.12, Git and Python 3.12 on Linux x86-64. Go dependencies are vendored. The checks below run without private submodules.

<details>
<summary><strong>Build a development CLI and run the public checks</strong></summary>

```bash
export GOTOOLCHAIN=local GOWORK=off GOENV=off GOPROXY=off
out=$(mktemp -d)
CGO_ENABLED=0 go build -mod=vendor -trimpath -buildvcs=false \
  -ldflags="-buildid= -X main.version=0.1.0-dev -X main.commit=$(git rev-parse HEAD)" \
  -o "$out/argus" ./cmd/argus
"$out/argus" --version
python3 -B scripts/regressions.py --go "$(command -v go)"
go vet -mod=vendor ./...
python3 -B scripts/check_cli.py "$out/argus"
python3 -B scripts/regressions.py
```

</details>

[Architecture](docs/ARCHITECTURE.md) · [SDK compatibility](docs/SDK-COMPATIBILITY.md) · [Implementation status](docs/STATUS.md) · [Contributing](CONTRIBUTING.md) · [Support](SUPPORT.md)

Argus source is licensed under [Apache-2.0](LICENSE). Vendored dependencies retain their own licenses and [notices](NOTICE). [Optional private modules](docs/REPOSITORIES.md) are governed separately.

[Specification and acceptance criteria for v0.1.0](docs/SPECIFICATION.ru.md) (in Russian)

---

<p align="center">
  <strong>Argus</strong> &nbsp;·&nbsp; <a href="https://github.com/Animus-OSC/argus-sdk">Argus SDK</a> &nbsp;·&nbsp; <a href="https://github.com/Animus-OSC/luka-sdk">Luka SDK</a>
  <br />
  <sub><a href="https://github.com/Animus-OSC">ANIMUS OSC</a> &nbsp;·&nbsp; <a href="CONTRIBUTING.md">Contributing</a> &nbsp;·&nbsp; <a href="SECURITY.md">Security</a> &nbsp;·&nbsp; <a href="LICENSE">License · Apache-2.0</a></sub>
</p>
