# Verify and run Argus for Linux x86-64

This is the procedure for v0.1.0. Availability, review, qualification
and publication are separate decisions. A `-dev` build is a local snapshot.
Keep it out of deployment gates. Never rename it to a release.

## Check the origin before using a binary

Obtain the approved full commit independently from a reviewed release record.
Use an empty directory. The following online procedure requires Git, a recent
GitHub CLI with attestation support, network access and, for GitHub CLI,
authentication. For the separate anonymous download test use the exact five
public URLs under `https://github.com/Animus-OSC/argus-connection/releases/download/v0.1.0/`
from a clean machine without cookies, access tokens or stored credentials.
Check both downloads against the same approval record. Reject a missing,
draft, superseded, revoked or prerelease build.

```bash
set -euo pipefail
repo=Animus-OSC/argus-connection
tag=v0.1.0
: "${APPROVED_SHA:?set the independently approved full Git commit}"
[[ $APPROVED_SHA =~ ^[0-9a-f]{40}$ ]]
gh release verify "$tag" -R "$repo"
gh release download "$tag" -R "$repo"
archive=argus_0.1.0_linux_amd64.tar.gz
sbom=argus_0.1.0_linux_amd64.spdx.json
for file in "$archive" "$sbom" BUILDINFO.json VERIFICATION.md SHA256SUMS; do
  gh release verify-asset "$tag" "$file" -R "$repo"
done
for file in "$archive" "$sbom" SHA256SUMS; do
  gh attestation verify "$file" -R "$repo" \
    --signer-workflow "$repo/.github/workflows/release.yml" \
    --signer-digest "$APPROVED_SHA" --source-digest "$APPROVED_SHA" \
    --source-ref "refs/tags/$tag"
done
sha256sum --strict -c SHA256SUMS
```

Check the release attestation's immutable tag, commit and complete asset list.
Inspect the recorded workflow and the reviewed job identity. In the trusted
source checkout, compare `git rev-parse 'refs/tags/v0.1.0^{commit}'` with
`$APPROVED_SHA`. A mismatch or missing attestation stops acceptance. The
[release](https://cli.github.com/manual/gh_release_verify),
[asset](https://cli.github.com/manual/gh_release_verify-asset) and
[build](https://cli.github.com/manual/gh_attestation_verify) checks serve
different purposes. Offline `sha256sum --strict -c SHA256SUMS` detects
corruption when the list is trusted. Anyone replacing the whole set can
recompute the list.

## Try the two offline examples

After verification, unpack the archive into a new private directory.
Use a dedicated, unprivileged Linux x86-64 account. Run this Bash snippet
from the extracted root with network access disabled. The executable needs
no interpreter, Go installation, credentials, model, GPU or active service for
`audit`. The shell example also uses `mktemp` and `grep`.

```bash
(
  set -euo pipefail
  umask 077
  ./argus --version
  s="$(pwd -P)/examples/audit-finalizer"
  d="$(mktemp -d)"
  pin=sha256:76028d172f4a5e95c17f4c8485bf6dab4b74a179055af72d11907917fa86a053
  for case_id in pass incomplete; do
    rc=0
    ./argus audit --plan "$s/plan.json" --plan-sha256 "$pin" \
      --results "$s/results-$case_id.json" --artifacts "$s/evidence" \
      --out "$d/$case_id.md" || rc=$?
    if [[ $case_id == pass ]]; then
      test "$rc" -eq 0
      grep -Fx 'Result: **PASS**' "$d/pass.md"
    else
      test "$rc" -eq 2
      grep -Fx 'Result: **BLOCKED**' "$d/incomplete.md"
      grep -F '| e2e | NOT_RUN | NOT_RUN |' "$d/incomplete.md"
    fi
  done
  printf 'Reports saved in %s\n' "$d"
)
```

Compare `--version` with the approved version, SHA and `linux/amd64` in
`BUILDINFO.json`. The examples are synthetic. Three passing observations
leave one required group unaccounted for. Collect E2E evidence for the
same plan and run. Never delete a mandatory group to obtain a pass.
For real inputs use an independently approved plan digest and trusted
collector. See the audit contract in `docs/AUDIT-CONTRACT.md`.

| Exit | Meaning | Action |
|---|---|---|
| 0 | PASS | Review the scope and trust of the collected observations |
| 1 | FAIL | Inspect the known failure |
| 2 | BLOCKED or invalid input | Inspect missing groups, evidence or the diagnostic if there is no report |
| 4 | UNCERTAIN | Reconcile the original attempt before any retry |

The optional execution commands require additional Linux isolation,
Bubblewrap, prlimit, Python 3.12, user and network namespaces. Consult
the source tree for the exact fixture and DataLab constraints.

## Повторная проверка

Скачайте пять файлов в новый каталог. Сверьте тег, источник сборки,
коммит и контрольные суммы по первой инструкции. Распакуйте проверенный
архив в отдельную папку. Отключите сеть. Запустите второй блок из корня
распакованной поставки обычным пользователем Linux x86-64. Для аудита
хватает бинарника. Команды примера используют Bash, mktemp и grep.

В первом отчёте ожидаются четыре группы и PASS (0). Во втором успешны
три группы, у E2E нет наблюдения. Результат BLOCKED (2) и строка NOT_RUN
указывают на пропуск. Проверьте наличие самого отчёта, код 2 возможен и
при ошибке входных данных. FAIL (1) указывает на подтверждённую ошибку.
При UNCERTAIN (4) выясните результат первой попытки до повтора. Хеш плана
для собственных данных храните отдельно. Набор сумм из той же загрузки
сам по себе не подтверждает происхождение.

## Reproduce from source

Start from a clean, reviewed checkout of the exact approved commit in an
offline environment. Verify the Git objects, vendored dependencies,
`modules.lock.json`, public SDK checkout and toolchain provenance
independently. Never initialize private submodules. Use trusted, quiescent
paths. The source builder needs Git, Python 3.12, zlib, Go 1.26.10 and a
native Linux x86-64 host. Match the Python patch level and zlib version
in `BUILDINFO.json` for exact regeneration. Supply an absolute trusted Go path. The release
workflow must be present at the tag, and the SDK must provide all six v1
schemas at its pinned commit. Work outside the source tree for all outputs.

```bash
set -euo pipefail
: "${APPROVED_SHA:?}" "${ARGUS_GO_BIN:?}" "${DOWNLOAD_DIR:?}" "${APPROVED_SUMS_SHA256:?}"
test "$(git rev-parse HEAD)" = "$APPROVED_SHA"
out="$(mktemp -d)/rebuild"
python3.12 -B scripts/release.py build --go "$ARGUS_GO_BIN" \
    --commit "$APPROVED_SHA" --out "$out"
python3.12 -B scripts/release.py verify --out "$DOWNLOAD_DIR" \
    --commit "$APPROVED_SHA" --expected-sums "$APPROVED_SUMS_SHA256"
cmp "$out/argus_0.1.0_linux_amd64.tar.gz" "$DOWNLOAD_DIR/argus_0.1.0_linux_amd64.tar.gz"
```

Set `APPROVED_SUMS_SHA256` from the verified attestation. The workflow
records its own numeric GitHub run ID via `--run-id`. The script never
publishes. `verify` reconstructs the exact inventory, expected metadata and
public inputs from the checked-out commit without running downloaded code.
An independent rebuild and archive comparison also checks the executable.
Record both SHA-256 values, commit, tool versions, platform, operator,
run links and observed outcomes. A different archive stops qualification.
Report non-sensitive mismatches at
[Issues](https://github.com/Animus-OSC/argus-connection/issues).
Use the repository security policy for confidential findings.

The build uses an empty cache, module downloads disabled, `-mod=vendor`,
`-trimpath`, fixed linker variables and no host VCS metadata. USTAR entries
are regular files in byte order with UID, GID and timestamps zero, fixed
permissions and empty owner names. Gzip uses level 9 and time zero.
The SPDX 2.3 inventory distinguishes the Go runtime in the executable
from the source dependencies of tests and optional adapters. Its source
timestamp is the commit timestamp. Review new licenses on dependency changes.

On a development checkout, add `--preview` to both commands and use the
local Git SHA. This also permits Go 1.26.12 and a cross-build using only
the CLI source subset plus the vendor manifest. The development package
records declared module pins. It does not qualify SDK, native execution,
the tag or publication.

## Withdrawal

For a false pass, disclosure, integrity failure or provenance mismatch,
disable automatic approval and quarantine the exact version and hashes.
Reconcile affected decisions from trusted evidence. Publish a reviewed
warning with affected versions, impact, mitigation and corrected version
when available. Use a previously accepted version only after validating
its provenance and scope. Otherwise require manual review. Test the
integration's deny rule against the withdrawn digest and tag. Issue the fix
under a fresh tag with new attestations and independent verification.
Keep the prior evidence and never replace previously distributed bytes.
