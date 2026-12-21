# Integrations

Implemented: public Go interfaces, synthetic adapters, optional caller-supplied Temporal adapter, a separate external-adapter example module and provider-neutral offline audit finalization. See [audit CLI](AUDIT-CONTRACT.md).

Design: GitHub Actions, GitLab CI, Jenkins and Zuul adapters over a shared task/evidence contract. Kubernetes is an execution backend; Helm packages deployment. None is mandatory for the OSS core.

The public SDK is a client/contracts boundary. A future MCP server exposes bounded planning/start/status/report operations through authorized APIs; no model-selected arbitrary shell or deployment authority is implied.

DataLab is an optional private testbed. Its free SDK does not embed Control Plane, Data Plane, database migrations or platform deployment source.

The [pinned SDK profile](SDK-UNIT-PROFILE.md) is a provider-neutral local/CI entrypoint producing its own audit inputs and Markdown. Actual hosted provider adapters and their failure-recovery behavior are not certified by that local command.

## CI finalization

The trusted scheduler fixes the approved plan and digest before starting any tests. Keep the digest outside the candidate checkout. Create the observations from independently collected terminal records. Preserve a missing stage as missing. Do not count discovered or skipped checks as completed. A collector that never observed completion reports UNCERTAIN. The finalizer does not run those commands.

    umask 077
    run=$(mktemp -d) || exit 2
    rc=0
    "$ARGUS" audit --plan "$PLAN" --plan-sha256 "$APPROVED_DIGEST" \
      --results "$RESULTS" --artifacts "$EVIDENCE" --out "$run/audit.md" || rc=$?
    printf '%s\n' "$rc" > "$run/exit-code" || exit 2
    printf 'Audit directory %s\n' "$run"
    exit "$rc"

Use absolute paths. Record the binary digest, --version, scheduler run ID, source revision and actual process status in a trusted run record. Have a separate always-run step collect the private report and status. Preserve both failures if collection fails. A missing process result, missing report or failed collection blocks acceptance. Reconcile the original run before retrying an unknown outcome.
