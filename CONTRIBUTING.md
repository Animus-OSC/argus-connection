# Contributing to Argus

Start with [the two synthetic audits](docs/REPRODUCE.md). They exercise the same plan with two independent result files. A new collaborator needs no private repository or service account.

## Local checks

Use a clean checkout on Linux x86-64 with Go 1.26.12 and Python 3.12. The core uses vendored dependencies. Run these commands in Bash at the checkout root.

```bash
set -eu
git rev-parse HEAD
export GOTOOLCHAIN=local GOPROXY=off GOSUMDB=off
go version
go test -mod=vendor -count=1 ./pkg/audit ./pkg/evidence
python3 -B -m unittest discover -s scripts -p 'test_*.py' -v
```

For full verification use a disposable non-root Linux environment with user and network namespaces, Bubblewrap, Git, prlimit, iproute2, util-linux, Python 3.12 and a C compiler for the race detector. Set `ARGUS_GO_BIN` to the absolute path of Go 1.26.12 and run `bash scripts/verify-offline.sh`. If the host denies isolation, record the missing prerequisite. Keep the boundary intact. [SDK compatibility](docs/SDK-COMPATIBILITY.md) and [DataLab profile checks](docs/SDK-UNIT-PROFILE.md) have separate inputs.

## Small contributions

Search [existing issues](https://github.com/Animus-OSC/argus-connection/issues?q=is%3Aissue) including closed ones before starting. Ask in the relevant thread for a maintainer to take ownership of the replies. The roles below designate review areas. Confirm an individual responder before starting a new task.

| Proposed task | Checkable completion condition | Review area |
|---|---|---|
| Read-only Linux prerequisites | Show how to check tools, effective UID and namespace availability in a disposable process. Demonstrate one missing-tool case without installing software or changing host settings. | Runtime maintainers |
| Explain a verified failure | Extract the FAIL base from the [public receipt corpus](pkg/evidence/testdata/receipt-wire-v1.json). Show the independent digest, the verified result and exit 0 while preserving FAIL. Show exit 2 for a changed digest. | Evidence maintainers |
| Trace the fixed demo | Map [both calculator tests](examples/synthetic-project/tests/test_calculator.py) to the expected count and outputs. Explain why a skipped test cannot count and why a fixture success does not qualify an external project. | Documentation maintainers |

## Submit one focused change

- Include a minimal failing example, the corrected behavior and a refusal case. Record exact source commits, commands, named tests, exit codes, skipped work and remaining limits in the PR template.
- Run `gofmt` on changed Go files. Preserve stable contracts, dependency notices and Apache-2.0 licensing. Avoid unrelated formatting, vendor edits and private module initialization.
- Request independent review for changes to execution, trust boundaries, evidence or delivery. A synthetic pass covers only the exercised fixture.
- Use public synthetic data. Keep secrets, internal identifiers, logs, credentials, private source, model weights and datasets out of commits. Follow [security guidance](SECURITY.md) and the [code of conduct](CODE_OF_CONDUCT.md).
