# Why three successful checks give BLOCKED

**Почему три успешные проверки дают BLOCKED** — в утверждённом плане четыре группы. В неполном наборе для E2E нет наблюдения. Argus отмечает пропуск как `NOT_RUN` и возвращает 2. Успех остальных проверок остаётся виден.

The [plan](../examples/audit-finalizer/plan.json) requires unit, security, ML and E2E. Compare the [complete observations](../examples/audit-finalizer/results-pass.json) with the [incomplete observations](../examples/audit-finalizer/results-incomplete.json). Both are structurally valid. All reported checks passed. Only the first set covers the entire approved plan.

| Report field | Complete | Incomplete |
|---|---|---|
| Unit, security, ML | PASS | PASS |
| E2E reported / assessed | PASS / PASS | NOT_RUN / NOT_RUN |
| Aggregate | PASS | BLOCKED |
| Process exit | 0 | 2 |

## Try it offline

Use Linux x86-64 and Bash. No account is needed. All files are [public synthetic fixtures](../examples/audit-finalizer/). The audit reads observations and evidence without executing project tests. A ready binary needs no Go, Python, Git, model or network connection.

If building the candidate from a reviewed checkout, run the following with Go 1.26.12 and Git at its root. Keep the output outside the checkout. When using a verified archive instead, start at the extracted root and skip this block.

```bash
set -eu
git rev-parse HEAD
build=$(mktemp -d)
bin="$build/argus"
CGO_ENABLED=0 GOTOOLCHAIN=local GOPROXY=off GOSUMDB=off \
  go build -buildvcs=false -mod=vendor -trimpath -ldflags="-buildid= -X main.version=0.1.0 -X main.commit=$(git rev-parse HEAD)" -o "$bin" ./cmd/argus
```

Run these commands in the same shell. For the archive use `bin=./argus`. Start timing when you open these instructions and stop when you can explain the first report.

```bash
(
  set -euo pipefail
  umask 077
  bin=${bin:-./argus}
  "$bin" --version
  sample="$(pwd -P)/examples/audit-finalizer"
  work=$(mktemp -d)
  out="$(cd "$work" && pwd -P)/two reports"
  mkdir "$out"
  digest=sha256:76028d172f4a5e95c17f4c8485bf6dab4b74a179055af72d11907917fa86a053
  for name in pass incomplete; do
    rc=0
    "$bin" audit --plan "$sample/plan.json" --plan-sha256 "$digest" \
      --results "$sample/results-$name.json" --artifacts "$sample/evidence" \
      --out "$out/$name.md" || rc=$?
    printf '%s exit %s\n' "$name" "$rc"
    test -s "$out/$name.md"
    if [ "$name" = pass ]; then
      test "$rc" -eq 0
      grep -Fx 'Result: **PASS**' "$out/pass.md"
      grep -F '| e2e | PASS | PASS |' "$out/pass.md"
    else
      test "$rc" -eq 2
      grep -Fx 'Result: **BLOCKED**' "$out/incomplete.md"
      grep -F '| e2e | NOT_RUN | NOT_RUN |' "$out/incomplete.md"
    fi
  done
  printf 'Read the reports in %s\n' "$out"
)
```

Exit 2 alone is ambiguous. The expected incomplete result also needs the BLOCKED verdict and the missing E2E row. If the report is absent, examine stderr and [diagnose the inputs](../SUPPORT.md). In your own workflow, approve the complete plan before execution and store its digest independently. Preserve the failed or missing attempt when collecting new evidence.

## Share a result

[Send an optional reproduction report](https://github.com/Animus-OSC/argus-connection/issues/new?template=reproduce.yml) after the form is available on the default branch. GitHub requires an account to post. Include the version, platform, example, expected and observed results, codes and time to first understanding. Keep private paths and logs local. Send security concerns through [SECURITY.md](../SECURITY.md).
